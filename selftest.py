"""Bina API keys ke render pipeline ka self-test.

Chalao:  .venv\\Scripts\\python selftest.py
Ye dummy images, tone audio aur Hindi captions se ek chhoti video banata hai
aur outputs/_selftest/final.mp4 par save karta hai. Agar ye ban gayi to
FFmpeg, font aur captions sahi kaam kar rahe hain.
"""

import math
import struct
import sys
import wave
from pathlib import Path

from PIL import Image, ImageDraw

import captions
import config
import pipeline
import script_gen
import video


def _make_image(path, color_a, color_b, label):
    width, height = 1024, 1024
    image = Image.new("RGB", (width, height))
    pixels = image.load()
    for y in range(height):
        t = y / (height - 1)
        for x in range(width):
            s = x / (width - 1)
            r = int(color_a[0] * (1 - t) + color_b[0] * t + 20 * s)
            g = int(color_a[1] * (1 - t) + color_b[1] * t)
            b = int(color_a[2] * (1 - t) + color_b[2] * t)
            pixels[x, y] = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
    draw = ImageDraw.Draw(image)
    draw.ellipse((312, 312, 712, 712), fill=(250, 240, 230))
    draw.text((430, 480), label, fill=(20, 20, 20))
    image.save(path, "JPEG", quality=92)
    return path


def _make_tone(path, seconds=2.5, freq=220.0):
    rate = 44100
    frames = int(rate * seconds)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        samples = bytearray()
        for n in range(frames):
            value = int(2500 * math.sin(2 * math.pi * freq * n / rate))
            samples += struct.pack("<h", value)
        handle.writeframes(bytes(samples))
    return path


def main():
    out_dir = config.OUTPUTS_DIR / "_selftest"
    out_dir.mkdir(parents=True, exist_ok=True)
    print("font:", config.caption_font_path())
    try:
        from PIL import features
        print("raqm (Hindi shaping):", features.check("raqm"))
    except Exception as exc:
        print("raqm check fail:", exc)

    sample = {
        "title": "Self Test",
        "scenes": [
            {"narration": "रात के बारह बजे एक सुनसान स्टेशन पर अकेली लड़की खड़ी थी।", "image_prompt": "test one"},
            {"narration": "तभी पीछे से किसी ने धीरे से उसका नाम पुकारा।", "image_prompt": "test two"},
        ],
    }
    parsed = script_gen.normalize_script(sample)
    print("normalize_script:", len(parsed["scenes"]), "scenes")
    kind, _ = pipeline.parse_prompt_input('{"topic": "ek darawni kahani"}')
    print("parse_prompt_input json:", kind)

    image_paths = [
        _make_image(out_dir / "img_01.jpg", (25, 20, 60), (90, 20, 40), "1"),
        _make_image(out_dir / "img_02.jpg", (10, 45, 60), (15, 15, 30), "2"),
    ]
    wav_paths = [
        video.normalize_audio(_make_tone(out_dir / "tone_01.wav"), out_dir / "voice_01.wav"),
        video.normalize_audio(_make_tone(out_dir / "tone_02.wav", freq=180.0), out_dir / "voice_02.wav"),
    ]
    wav_paths, audio_durations, scene_durations = pipeline._fit_timing(wav_paths, out_dir)
    print("scene durations:", [round(d, 2) for d in scene_durations])

    clips = []
    for index, scene in enumerate(parsed["scenes"]):
        overlays = []
        for chunk_index, (chunk, start, end) in enumerate(captions.caption_timings(scene["narration"], audio_durations[index])):
            png = out_dir / f"cap_{index + 1:02d}_{chunk_index + 1:02d}.png"
            captions.render_caption(chunk, png)
            overlays.append((png, start, min(end, scene_durations[index])))
        clip = out_dir / f"scene_{index + 1:02d}.mp4"
        video.build_scene_clip(image_paths[index], wav_paths[index], scene_durations[index], overlays, clip)
        clips.append(clip)
        print("scene clip:", clip.name, clip.stat().st_size, "bytes")

    final = out_dir / "final.mp4"
    video.concat_clips(clips, final)
    print("final:", final, final.stat().st_size, "bytes")

    frame = out_dir / "frame_check.png"
    video.extract_frame(final, frame, timestamp=audio_durations[0] * 0.4)
    print("frame extracted:", frame)
    print("SELFTEST OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("SELFTEST FAILED:", exc)
        sys.exit(1)
