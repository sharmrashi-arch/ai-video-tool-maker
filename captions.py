import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config

MAX_CHARS = 72
SENTENCE_SPLIT = re.compile(r"(?<=[।!?\.])\s+")

FONT_SIZE = 56
CENTER_Y_RATIO = 0.745
MAX_TEXT_WIDTH = 870


def split_into_chunks(text, max_chars=MAX_CHARS):
    text = " ".join((text or "").split())
    if not text:
        return []
    sentences = [s.strip() for s in SENTENCE_SPLIT.split(text) if s.strip()]
    chunks = []
    for sentence in sentences:
        if len(sentence) <= max_chars:
            if chunks and len(chunks[-1]) + 1 + len(sentence) <= max_chars:
                chunks[-1] = chunks[-1] + " " + sentence
            else:
                chunks.append(sentence)
        else:
            current = ""
            for word in sentence.split():
                candidate = (current + " " + word).strip()
                if len(candidate) <= max_chars:
                    current = candidate
                else:
                    if current:
                        chunks.append(current)
                    current = word
            if current:
                chunks.append(current)
    return chunks or [text]


def caption_timings(text, duration):
    chunks = split_into_chunks(text)
    total_chars = sum(len(c) for c in chunks) or 1
    result = []
    cursor = 0.0
    for chunk in chunks:
        end = cursor + duration * (len(chunk) / total_chars)
        result.append((chunk, round(cursor, 3), round(end, 3)))
        cursor = end
    return result


def wrap_text(draw, text, font, max_width):
    words = text.split()
    lines = []
    current = ""
    for word in words:
        candidate = (current + " " + word).strip()
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def render_caption(text, out_path, font_path=None):
    font_path = font_path or config.caption_font_path()
    if not font_path:
        raise RuntimeError(
            "Caption font nahi mila. assets/fonts mein koi .ttf file rakho ya .env mein CAPTION_FONT set karo."
        )

    width, height = config.WIDTH, config.HEIGHT
    font = ImageFont.truetype(font_path, FONT_SIZE)
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    lines = wrap_text(draw, text, font, MAX_TEXT_WIDTH)
    ascent, descent = font.getmetrics()
    line_height = int((ascent + descent) * 1.16)
    block_height = line_height * len(lines)

    center_x = width // 2
    center_y = int(height * CENTER_Y_RATIO)
    top = center_y - block_height // 2

    max_line_width = max(draw.textlength(line, font=font) for line in lines)
    pad_x, pad_y = 42, 30
    box = [
        center_x - max_line_width / 2 - pad_x,
        top - pad_y,
        center_x + max_line_width / 2 + pad_x,
        top + block_height + pad_y,
    ]
    draw.rounded_rectangle(box, radius=32, fill=(0, 0, 0, 145))

    for index, line in enumerate(lines):
        line_center_y = top + index * line_height + (ascent + descent) / 2
        draw.text(
            (center_x, line_center_y),
            line,
            font=font,
            fill=(255, 255, 255, 255),
            anchor="mm",
            stroke_width=4,
            stroke_fill=(0, 0, 0, 255),
        )

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    return out_path
