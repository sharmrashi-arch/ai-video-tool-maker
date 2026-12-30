import hashlib
import json
import os
import shutil
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import captions
import config
import images
import script_gen
import video
import voice

SCENE_MODES = ["zoom_in", "zoom_out", "pan_right", "zoom_in", "pan_left", "tilt_up", "zoom_out", "pan_right", "zoom_in", "pan_left"]
BASE_PAD = 0.45
TIME_EPS = 0.001


def _looks_like_json(text):
    stripped = (text or "").strip()
    return stripped.startswith("{") or stripped.startswith("[")


def parse_prompt_input(raw_text, style="auto"):
    raw = (raw_text or "").strip()
    if not raw:
        raise ValueError("Prompt khali hai.")
    if not _looks_like_json(raw):
        return "topic", raw

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON galat hai: {exc}")

    if isinstance(data, dict) and isinstance(data.get("scenes"), list):
        return "script", script_gen.normalize_script(data, default_style=style)
    if isinstance(data, list):
        return "script", script_gen.normalize_script({"scenes": data}, default_style=style)
    if isinstance(data, dict):
        topic = data.get("topic") or data.get("prompt") or data.get("idea")
        if topic:
            return "topic", str(topic).strip()
        raise ValueError("JSON mein 'scenes' list ya 'topic' / 'prompt' hona chahiye.")
    raise ValueError("JSON samajh nahi aaya.")


def _fit_timing(wav_paths, audio_dir):
    durations = [video.wav_duration(path) for path in wav_paths]
    count = len(wav_paths)

    if sum(durations) + BASE_PAD * count > config.TARGET_MAX:
        max_speech = max(1.0, (config.TARGET_MAX - 1.0) - BASE_PAD * count)
        factor = min(1.30, sum(durations) / max_speech)
        if factor > 1.02:
            for index, path in enumerate(wav_paths):
                sped = audio_dir / f"voice_{index + 1:02d}_fit.wav"
                video.change_speed(path, sped, factor)
                wav_paths[index] = sped
            durations = [video.wav_duration(path) for path in wav_paths]

    speech_total = sum(durations)
    pad = BASE_PAD
    if speech_total + pad * count < config.TARGET_MIN:
        pad = BASE_PAD + ((config.TARGET_MIN + 2.0) - (speech_total + BASE_PAD * count)) / count

    if speech_total + pad * count > config.TARGET_MAX:
        pad = max(0.15, (config.TARGET_MAX - 0.5 - speech_total) / count)

    scene_durations = [d + pad for d in durations]
    return wav_paths, durations, scene_durations


def _sha1_of(path):
    try:
        return hashlib.sha1(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def _collect_reuse_sources(old_script, old_manifest, images_dir, audio_dir):
    image_sources = defaultdict(list)
    voice_sources = defaultdict(list)
    if not isinstance(old_script, dict):
        return image_sources, voice_sources

    manifest_scenes = old_manifest.get("scenes") if isinstance(old_manifest, dict) else None

    def manifest_entry(index):
        if isinstance(manifest_scenes, list) and 0 <= index < len(manifest_scenes):
            entry = manifest_scenes[index]
            if isinstance(entry, dict):
                return entry
        return None

    for index, scene in enumerate(old_script.get("scenes") or []):
        if not isinstance(scene, dict):
            continue
        image_prompt = scene.get("image_prompt") or ""
        narration = scene.get("narration") or ""
        entry = manifest_entry(index)

        image_path = images_dir / f"img_{index + 1:02d}.jpg"
        if image_prompt and image_path.is_file():
            expected = (entry or {}).get("image_sha1")
            if not expected or _sha1_of(image_path) == expected:
                image_sources[image_prompt].append(index)

        wav_path = audio_dir / f"voice_{index + 1:02d}.wav"
        if narration and wav_path.is_file():
            expected = (entry or {}).get("voice_sha1")
            if not expected or _sha1_of(wav_path) == expected:
                voice_sources[narration].append(index)

    return image_sources, voice_sources


def _match_reuse(scenes, sources, field):
    matched = {}
    claimed = set()
    for index, scene in enumerate(scenes):
        key = scene.get(field) or ""
        for old_index in sources.get(key, []):
            if old_index not in claimed:
                claimed.add(old_index)
                matched[index] = old_index
                break
    return matched


def _copy_via_staging(reuse_tmp, copies, src_dir, dst_dir, name_fmt, sub):
    if not copies:
        return
    stage_dir = reuse_tmp / sub
    stage_dir.mkdir(parents=True, exist_ok=True)
    staged = []
    for new_index, old_index in copies.items():
        src = src_dir / name_fmt.format(index=old_index + 1)
        dst_stage = stage_dir / name_fmt.format(index=new_index + 1)
        shutil.copyfile(src, dst_stage)
        staged.append((dst_stage, dst_dir / name_fmt.format(index=new_index + 1)))
    for src, dst in staged:
        os.replace(str(src), str(dst))


def _load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def run_job(job_id, raw_text, style, update, reuse=False):
    job_dir = config.OUTPUTS_DIR / job_id
    images_dir = job_dir / "images"
    audio_dir = job_dir / "audio"
    caps_dir = job_dir / "captions"
    clips_dir = job_dir / "clips"
    for folder in (images_dir, audio_dir, caps_dir, clips_dir):
        folder.mkdir(parents=True, exist_ok=True)

    version = str(int(time.time() * 1000))
    old_script = None
    old_manifest = None
    if reuse:
        old_script = _load_json(job_dir / "script.json")
        old_manifest = _load_json(job_dir / "manifest.json")

    # 1) Script
    update(step="script", progress=3, message="Script taiyar ho rahi hai...")
    kind, value = parse_prompt_input(raw_text, style)
    if kind == "topic":
        script = script_gen.generate_script(value, style=style)
    else:
        script = value

    scenes = script["scenes"]
    count = len(scenes)
    update(
        step="script",
        progress=8,
        title=script.get("title", "AI Video"),
        script=script,
        message=f"Script taiyar: {count} scenes — \"{script.get('title', '')}\"",
    )

    reuse_tmp = job_dir / "_reuse"
    if reuse_tmp.exists():
        shutil.rmtree(reuse_tmp, ignore_errors=True)

    image_reuse, voice_reuse = {}, {}
    if reuse and old_script:
        image_sources, voice_sources = _collect_reuse_sources(old_script, old_manifest, images_dir, audio_dir)
        image_reuse = _match_reuse(scenes, image_sources, "image_prompt")
        voice_reuse = _match_reuse(scenes, voice_sources, "narration")
        _copy_via_staging(reuse_tmp, image_reuse, images_dir, images_dir, "img_{index:02d}.jpg", "images")
        _copy_via_staging(reuse_tmp, voice_reuse, audio_dir, audio_dir, "voice_{index:02d}.wav", "audio")

    # 2) Images
    update(step="images", progress=10, message=f"Images ban rahi hain (0/{count})...")
    image_paths = [None] * count

    def thumbs():
        query = f"?v={version}"
        return [
            f"/outputs/{job_id}/images/img_{i + 1:02d}.jpg{query}"
            for i in range(count)
            if image_paths[i] is not None
        ]

    completed = 0
    for index in sorted(image_reuse):
        image_paths[index] = images_dir / f"img_{index + 1:02d}.jpg"
        completed += 1
        update(
            step="images",
            progress=10 + int(40 * completed / count),
            message=f"Image {completed}/{count} taiyar (reused)",
            images=thumbs(),
        )

    def image_task(index, scene):
        out = images_dir / f"img_{index + 1:02d}.jpg"
        images.generate_image(scene["image_prompt"], out)
        return index, out

    missing_images = [i for i in range(count) if i not in image_reuse]
    if missing_images:
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = {executor.submit(image_task, i, scenes[i]): i for i in missing_images}
            for future in as_completed(futures):
                index, path = future.result()
                image_paths[index] = path
                completed += 1
                update(
                    step="images",
                    progress=10 + int(40 * completed / count),
                    message=f"Image {completed}/{count} taiyar",
                    images=thumbs(),
                )

    # 3) Voiceover
    update(step="voice", progress=52, message=f"Voiceover ban raha hai (0/{count})...")
    wav_paths = [None] * count
    provider_used = None
    if reuse and isinstance(old_manifest, dict):
        provider_used = old_manifest.get("provider") or None

    for index, scene in enumerate(scenes):
        if index in voice_reuse:
            wav_paths[index] = audio_dir / f"voice_{index + 1:02d}.wav"
            update(
                step="voice",
                progress=52 + int(18 * (index + 1) / count),
                message=f"Voice {index + 1}/{count} taiyar (reused)",
            )
            continue
        path, provider = voice.generate_voice(scene["narration"], audio_dir / f"raw_{index + 1:02d}")
        provider_used = provider
        wav_paths[index] = video.normalize_audio(path, audio_dir / f"voice_{index + 1:02d}.wav")
        update(
            step="voice",
            progress=52 + int(18 * (index + 1) / count),
            message=f"Voice {index + 1}/{count} taiyar ({provider})",
        )

    update(step="voice", progress=71, message="Audio timing set ho rahi hai...")
    wav_paths, audio_durations, scene_durations = _fit_timing(wav_paths, audio_dir)

    # 4) Captions + render
    update(step="render", progress=73, message=f"Video render ho rahi hai (0/{count})...")

    clip_reuse = {}
    if reuse and isinstance(old_manifest, dict):
        old_scenes = old_manifest.get("scenes") or []
        old_audio = old_manifest.get("audio_durations") or []
        old_durations = old_manifest.get("scene_durations") or []
        old_wavs = old_manifest.get("wav_files") or []
        for index, scene in enumerate(scenes):
            old_index = image_reuse.get(index)
            if old_index is None or voice_reuse.get(index) != old_index:
                continue
            if old_index >= len(old_scenes) or old_index >= len(old_audio):
                continue
            if old_index >= len(old_durations) or old_index >= len(old_wavs):
                continue
            old_scene = old_scenes[old_index] if isinstance(old_scenes[old_index], dict) else {}
            if old_scene.get("narration") != scene["narration"]:
                continue
            if old_scene.get("image_prompt") != scene["image_prompt"]:
                continue
            if (index % len(SCENE_MODES)) != (old_index % len(SCENE_MODES)):
                continue
            if abs(float(old_audio[old_index]) - audio_durations[index]) > TIME_EPS:
                continue
            if abs(float(old_durations[old_index]) - scene_durations[index]) > TIME_EPS:
                continue
            if old_wavs[old_index] != Path(wav_paths[index]).name:
                continue
            old_clip = clips_dir / f"scene_{old_index + 1:02d}.mp4"
            expected = old_scene.get("clip_sha1")
            if not old_clip.is_file():
                continue
            if expected and _sha1_of(old_clip) != expected:
                continue
            clip_reuse[index] = old_index

    if clip_reuse:
        _copy_via_staging(reuse_tmp, clip_reuse, clips_dir, clips_dir, "scene_{index:02d}.mp4", "clips")

    clips = [None] * count
    for index, scene in enumerate(scenes):
        if index in clip_reuse:
            clips[index] = clips_dir / f"scene_{index + 1:02d}.mp4"
            update(
                step="render",
                progress=75 + int(22 * (index + 1) / count),
                message=f"Scene {index + 1}/{count} ready (reused)",
            )
            continue
        overlays = []
        timings = captions.caption_timings(scene["narration"], audio_durations[index])
        for chunk_index, (chunk, start, end) in enumerate(timings):
            png = caps_dir / f"cap_{index + 1:02d}_{chunk_index + 1:02d}.png"
            captions.render_caption(chunk, png)
            overlays.append((png, start, min(end, scene_durations[index])))

        clip = clips_dir / f"scene_{index + 1:02d}.mp4"
        video.build_scene_clip(
            image_paths[index],
            wav_paths[index],
            scene_durations[index],
            overlays,
            clip,
            mode=SCENE_MODES[index % len(SCENE_MODES)],
        )
        clips[index] = clip
        update(
            step="render",
            progress=75 + int(22 * (index + 1) / count),
            message=f"Scene {index + 1}/{count} render ho gaya",
        )

    update(step="render", progress=98, message="Saare scenes jod rahe hain...")
    final_path = job_dir / "final.mp4"
    video.concat_clips(clips, final_path)

    manifest = {
        "title": script.get("title", ""),
        "style": script.get("style", ""),
        "provider": provider_used or "",
        "audio_durations": list(audio_durations),
        "scene_durations": list(scene_durations),
        "wav_files": [Path(path).name for path in wav_paths],
        "scenes": [
            {
                "narration": scene["narration"],
                "image_prompt": scene["image_prompt"],
                "image_sha1": _sha1_of(images_dir / f"img_{index + 1:02d}.jpg"),
                "voice_sha1": _sha1_of(audio_dir / f"voice_{index + 1:02d}.wav"),
                "clip_sha1": _sha1_of(clips_dir / f"scene_{index + 1:02d}.mp4"),
            }
            for index, scene in enumerate(scenes)
        ],
        "updated_at": time.time(),
    }
    (job_dir / "script.json").write_text(
        json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (job_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    shutil.rmtree(reuse_tmp, ignore_errors=True)

    total_duration = sum(scene_durations)
    update(
        step="done",
        progress=100,
        status="done",
        message=f"Video taiyar hai! ({total_duration:.1f} sec)",
        video_url=f"/outputs/{job_id}/final.mp4?v={version}",
        duration=round(total_duration, 1),
        provider=provider_used,
    )
    return final_path


def edit_job(job_id, instruction, update):
    job_dir = config.OUTPUTS_DIR / job_id
    current = _load_json(job_dir / "script.json")
    if not isinstance(current, dict) or not current.get("scenes"):
        raise RuntimeError("Purani script nahi mili. Pehle video generate karo.")

    update(step="script", progress=3, message="Edit instruction samajh rahe hain...")
    new_script, summary = script_gen.edit_script(current, instruction)

    old_text = json.dumps(current, ensure_ascii=False, sort_keys=True)
    new_text = json.dumps(new_script, ensure_ascii=False, sort_keys=True)
    if old_text == new_text:
        raise RuntimeError("AI ne script mein koi change nahi kiya. Thoda alag ya zyada specific shabdon mein batao.")

    update(
        step="script",
        progress=8,
        title=new_script.get("title", "AI Video"),
        script=new_script,
        edit_note=summary,
        message=f"Edit apply ho gaya: {summary}",
    )
    return run_job(
        job_id,
        json.dumps(new_script, ensure_ascii=False),
        new_script.get("style") or "auto",
        update,
        reuse=True,
    )
