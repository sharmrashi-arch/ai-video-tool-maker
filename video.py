import os
import shutil
import subprocess
import wave
from pathlib import Path

import imageio_ffmpeg

import config


class RenderError(RuntimeError):
    pass


SCALE_W = 2160
SCALE_H = 3840


def ffmpeg_exe():
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args, timeout=900):
    command = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y"] + [str(a) for a in args]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    process = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=creationflags,
    )
    if process.returncode != 0:
        raise RenderError("ffmpeg fail ho gaya:\n" + (process.stderr or "")[-1500:])
    return process


def normalize_audio(src, dst_wav):
    dst_wav = Path(dst_wav)
    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg([
        "-i", str(src),
        "-vn",
        "-ac", "1",
        "-ar", "44100",
        "-c:a", "pcm_s16le",
        str(dst_wav),
    ])
    return dst_wav


def change_speed(src_wav, dst_wav, factor):
    src_wav, dst_wav = Path(src_wav), Path(dst_wav)
    if abs(factor - 1.0) < 0.01:
        shutil.copyfile(src_wav, dst_wav)
        return dst_wav
    run_ffmpeg([
        "-i", str(src_wav),
        "-filter:a", f"atempo={factor:.4f}",
        "-ac", "1",
        "-ar", "44100",
        "-c:a", "pcm_s16le",
        str(dst_wav),
    ])
    return dst_wav


def wav_duration(path):
    with wave.open(str(path), "rb") as handle:
        return handle.getnframes() / float(handle.getframerate())


def _zoom_params(mode, frames):
    total = max(int(frames), 1)
    center_x = "iw/2-(iw/zoom/2)"
    center_y = "ih/2-(ih/zoom/2)"

    if mode == "zoom_out":
        zoom = f"1.16-0.16*on/{total}"
        x, y = center_x, center_y
    elif mode == "pan_right":
        zoom = "1.12"
        x, y = f"(iw-iw/zoom)*on/{total}", center_y
    elif mode == "pan_left":
        zoom = "1.12"
        x, y = f"(iw-iw/zoom)*(1-on/{total})", center_y
    elif mode == "tilt_up":
        zoom = "1.12"
        x, y = center_x, f"(ih-ih/zoom)*(1-on/{total})"
    elif mode == "tilt_down":
        zoom = "1.12"
        x, y = center_x, f"(ih-ih/zoom)*on/{total}"
    else:
        zoom = f"1+0.16*on/{total}"
        x, y = center_x, center_y

    return zoom, x, y


def build_scene_clip(image_path, audio_wav, duration, captions, out_mp4, mode="zoom_in"):
    fps = config.FPS
    frames = max(1, int(round(duration * fps)))
    zoom, x_expr, y_expr = _zoom_params(mode, frames)

    inputs = ["-i", str(image_path), "-i", str(audio_wav)]
    overlays = []
    for png, start, end in captions:
        inputs += ["-i", str(png)]
        overlays.append((png, float(start), float(end)))

    graph = (
        f"[0:v]scale={SCALE_W}:{SCALE_H}:force_original_aspect_ratio=increase:flags=lanczos:in_range=full:out_range=limited,"
        f"crop={SCALE_W}:{SCALE_H},"
        f"zoompan=z={zoom}:x={x_expr}:y={y_expr}:d={frames}:s={config.WIDTH}x{config.HEIGHT}:fps={fps},"
        f"format=yuv420p[bg];"
        f"[1:a]apad[a]"
    )

    last_label = "bg"
    for index, (_, start, end) in enumerate(overlays):
        label = f"v{index + 1}"
        input_index = 2 + index
        graph += (
            f";[{last_label}][{input_index}:v]overlay=0:0:"
            f"enable='between(t,{start:.3f},{end:.3f})'[{label}]"
        )
        last_label = label

    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    args = inputs + [
        "-filter_complex", graph,
        "-map", f"[{last_label}]",
        "-map", "[a]",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-profile:v", "high",
        "-level", "4.2",
        "-pix_fmt", "yuv420p",
        "-r", str(fps),
        "-c:a", "aac",
        "-b:a", "160k",
        "-ar", "44100",
        "-ac", "2",
        "-t", f"{duration:.3f}",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    run_ffmpeg(args)
    return out_mp4


def concat_clips(clips, out_mp4):
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    list_file = out_mp4.parent / "concat_list.txt"
    lines = ["file '" + Path(clip).resolve().as_posix() + "'" for clip in clips]
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    run_ffmpeg([
        "-f", "concat",
        "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        "-movflags", "+faststart",
        str(out_mp4),
    ])
    return out_mp4


def extract_frame(video_path, out_png, timestamp):
    run_ffmpeg([
        "-ss", f"{timestamp:.3f}",
        "-i", str(video_path),
        "-frames:v", "1",
        str(out_png),
    ])
    return out_png
