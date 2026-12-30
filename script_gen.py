import json
import re
import time

import requests

import config


class ScriptError(RuntimeError):
    pass


STYLES = {
    "auto": {
        "label": "Auto (story ke hisaab se)",
        "guide": "Choose the single most fitting cinematic visual style for this story and keep it identical in every image prompt.",
    },
    "horror": {
        "label": "Horror / Suspense",
        "guide": "Visual style: dark cinematic horror film still, eerie atmosphere, deep shadows, fog, desaturated cold colors, unsettling details, dramatic low-key lighting, photorealistic.",
    },
    "story": {
        "label": "Story Telling",
        "guide": "Visual style: cinematic storytelling illustration, warm dramatic lighting, rich colors, detailed painterly digital art, emotional and immersive, consistent across all scenes.",
    },
    "cinematic3d": {
        "label": "Cinematic 3D",
        "guide": "Visual style: cinematic 3D animated movie still, high quality 3D render, soft global illumination, detailed textures, expressive characters, dramatic movie lighting.",
    },
    "mythology": {
        "label": "Mythology",
        "guide": "Visual style: grand Indian mythology epic art, divine golden lighting, ornate costumes and jewellery, dramatic skies, richly detailed painterly epic scene.",
    },
    "motivational": {
        "label": "Motivational",
        "guide": "Visual style: inspiring cinematic scene, golden hour lighting, epic composition, high contrast, uplifting mood, photorealistic.",
    },
    "documentary": {
        "label": "Documentary",
        "guide": "Visual style: realistic documentary photograph, natural lighting, authentic details, photojournalistic composition.",
    },
}

FALLBACK_IMAGE_PROMPT = "cinematic scene illustration, vertical 9:16 composition, main subject centered, atmospheric lighting, no text, no letters, no watermark, no borders"


def style_guide(style):
    key = (style or "auto").strip().lower()
    return STYLES.get(key, STYLES["auto"])["guide"]


def build_script_prompt(topic, style="auto", scenes=None):
    scenes = scenes or config.DEFAULT_SCENES
    return f"""You are a professional Hindi short-video scriptwriter and AI image prompt writer for viral 9:16 reels.

USER IDEA:
{topic}

TASK:
Write an original 50-60 second Hindi storytelling video script split into EXACTLY {scenes} scenes.

RULES:
1. "narration": Hindi in Devanagari script, natural spoken storytelling tone. Scene 1 must be a strong hook. Build suspense or emotion and end with a twist or a powerful closing line. Total narration across all scenes should be about 125-150 Hindi words (roughly 50-56 seconds of speech). Each scene should have 1-2 short sentences (about 10-16 words) that can be spoken in 4-6 seconds.
2. "image_prompt": English prompt for a text-to-image model showing the exact moment of that scene. Begin every image_prompt with the SAME recurring character/setting description copied word-for-word from "character_description" so all images stay visually consistent. Describe subject, action, environment, mood, camera angle and lighting. Always include "vertical 9:16 composition, main subject centered". End every image_prompt with: no text, no letters, no watermark, no captions, no borders.
3. {style_guide(style)}
4. Keep the same visual style in every image_prompt.
5. Everything must be original. Do not copy existing films, stories, characters, or artists' work.
6. Scene 1's image should be the thumbnail-worthy hook visual. The last scene's image should show the twist/climax.

Return ONLY valid JSON with this exact shape (no markdown, no explanation):
{{"title": "short Hindi title", "character_description": "one-line English description of the recurring character(s) and setting", "style": "style name", "scenes": [{{"narration": "Hindi narration", "image_prompt": "English image prompt"}}]}}
The scenes array must contain EXACTLY {scenes} objects."""


def extract_json(text):
    if not text:
        raise ScriptError("AI ne khali jawab diya.")
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError as exc:
            raise ScriptError(f"AI ka JSON samajh nahi aaya: {exc}")
    raise ScriptError("AI ke jawab mein JSON nahi mila.")


def _pick(data, keys):
    for key in keys:
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def normalize_script(data, default_style="auto"):
    if isinstance(data, list):
        data = {"scenes": data}
    if not isinstance(data, dict):
        raise ScriptError("Script JSON object hona chahiye.")
    raw_scenes = data.get("scenes")
    if not isinstance(raw_scenes, list) or not raw_scenes:
        raise ScriptError("JSON mein 'scenes' ki non-empty list chahiye.")

    title = _pick(data, ["title", "name", "heading"]) or "AI Video"
    style = _pick(data, ["style"]) or (default_style or "auto")
    character = _pick(data, ["character_description", "character", "characters"])

    scenes = []
    for index, item in enumerate(raw_scenes):
        if not isinstance(item, dict):
            raise ScriptError(f"Scene {index + 1} object hona chahiye.")
        narration = _pick(item, ["narration", "text", "script", "voiceover", "line", "hindi"])
        image_prompt = _pick(item, ["image_prompt", "prompt", "image", "visual", "imagePrompt", "scene_prompt"])
        if not narration:
            raise ScriptError(f"Scene {index + 1} mein 'narration' missing hai.")
        if not image_prompt:
            image_prompt = " ".join(part for part in [character, FALLBACK_IMAGE_PROMPT] if part)
        scenes.append({"narration": narration, "image_prompt": image_prompt})

    if len(scenes) > 15:
        raise ScriptError("Zyada se zyada 15 scenes allowed hain.")

    return {
        "title": title,
        "character_description": character,
        "style": style,
        "scenes": scenes,
    }


def _call_gemini(model, prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "x-goog-api-key": config.GEMINI_API_KEY,
        "Content-Type": "application/json",
    }
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.9,
            "responseMimeType": "application/json",
        },
    }
    response = requests.post(url, headers=headers, json=body, timeout=120)
    return response


def _error_text(response):
    try:
        payload = response.json()
        error = payload.get("error", {})
        if isinstance(error, dict):
            return error.get("message") or json.dumps(error)[:300]
    except ValueError:
        pass
    return response.text[:300]


def generate_script(topic, style="auto"):
    if not config.GEMINI_API_KEY:
        raise ScriptError("GEMINI_API_KEY .env mein set nahi hai.")

    prompt = build_script_prompt(topic, style=style)
    models = []
    for model in [config.GEMINI_MODEL] + config.GEMINI_FALLBACK_MODELS:
        if model and model not in models:
            models.append(model)

    last_error = "Gemini se jawab nahi mila."
    for model in models:
        attempts = 0
        while attempts < 3:
            attempts += 1
            try:
                response = _call_gemini(model, prompt)
            except requests.RequestException as exc:
                last_error = f"Network error: {exc}"
                time.sleep(2 * attempts)
                continue

            if response.status_code == 404:
                last_error = f"Model '{model}' available nahi hai."
                break
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = f"Gemini ({model}) error {response.status_code}: {_error_text(response)}"
                time.sleep(3 * attempts)
                continue
            if response.status_code != 200:
                raise ScriptError(f"Gemini ({model}) error {response.status_code}: {_error_text(response)}")

            try:
                payload = response.json()
                parts = payload["candidates"][0]["content"]["parts"]
                text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
            except (ValueError, KeyError, IndexError):
                raise ScriptError(f"Gemini ka jawab samajh nahi aaya: {response.text[:300]}")

            return normalize_script(extract_json(text), default_style=style)

    raise ScriptError(last_error)
