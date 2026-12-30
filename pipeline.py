import json
import shutil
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


def run_job(job_id, raw_text, style, update):
    job_dir = config.OUTPUTS_DIR / job_id
    images_dir = job_dir / "images"
    audio_dir = job_dir / "audio"
    caps_dir = job_dir / "captions"
    clips_dir = job_dir / "clips"
    for folder in (images_dir, audio_dir, caps_dir, clips_dir):
        folder.mkdir(parents=True, exist_ok=True)

    # 1) Script
    update(step="script", progress=3, message="Script taiyar ho rahi hai...")
    kind, value = parse_prompt_input(raw_text, style)
    if kind == "topic":
        script = script_gen.generate_script(value, style=style)
    else:
        script = value

    (job_dir / "script.json").write_text(
        json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    scenes = script["scenes"]
    count = len(scenes)
    update(
        step="script",
        progress=8,
        title=script.get("title", "AI Video"),
        script=script,
        message=f"Script taiyar: {count} scenes — \"{script.get('title', '')}\"",
    )

    # 2) Images
    update(step="images", progress=10, message=f"Images ban rahi hain (0/{count})...")

    def image_task(index, scene):
        out = images_dir / f"img_{index + 1:02d}.jpg"
        images.generate_image(scene["image_prompt"], out)
        return index, out

    image_paths = [None] * count
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(image_task, i, scene): i for i, scene in enumerate(scenes)}
        completed = 0
        for future in as_completed(futures):
            index, path = future.result()
            image_paths[index] = path
            completed += 1
            thumbnails = [
                f"/outputs/{job_id}/images/img_{i + 1:02d}.jpg"
                for i in range(count)
                if image_paths[i] is not None
            ]
            update(
                step="images",
                progress=10 + int(40 * completed / count),
                message=f"Image {completed}/{count} taiyar",
                images=thumbnails,
            )

    # 3) Voiceover
    update(step="voice", progress=52, message=f"Voiceover ban raha hai (0/{count})...")
    raw_audio = []
    provider_used = None
    for index, scene in enumerate(scenes):
        path, provider = voice.generate_voice(scene["narration"], audio_dir / f"raw_{index + 1:02d}")
        raw_audio.append(path)
        provider_used = provider
        update(
            step="voice",
            progress=52 + int(18 * (index + 1) / count),
            message=f"Voice {index + 1}/{count} taiyar ({provider})",
        )

    wav_paths = []
    for index, path in enumerate(raw_audio):
        wav_paths.append(video.normalize_audio(path, audio_dir / f"voice_{index + 1:02d}.wav"))

    update(step="voice", progress=71, message="Audio timing set ho rahi hai...")
    wav_paths, audio_durations, scene_durations = _fit_timing(wav_paths, audio_dir)

    # 4) Captions + render
    update(step="render", progress=73, message=f"Video render ho rahi hai (0/{count})...")
    clips = []
    for index, scene in enumerate(scenes):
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
        clips.append(clip)
        update(
            step="render",
            progress=75 + int(22 * (index + 1) / count),
            message=f"Scene {index + 1}/{count} render ho gaya",
        )

    update(step="render", progress=98, message="Saare scenes jod rahe hain...")
    final_path = job_dir / "final.mp4"
    video.concat_clips(clips, final_path)

    total_duration = sum(scene_durations)
    update(
        step="done",
        progress=100,
        status="done",
        message=f"Video taiyar hai! ({total_duration:.1f} sec)",
        video_url=f"/outputs/{job_id}/final.mp4",
        duration=round(total_duration, 1),
        provider=provider_used,
    )
    return final_path
