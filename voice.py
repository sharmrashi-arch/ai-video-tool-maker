import json
import time
from pathlib import Path

import requests

import config


class VoiceError(RuntimeError):
    pass


def _error_text(response):
    try:
        payload = response.json()
        if isinstance(payload, dict):
            for key in ("message", "error", "detail"):
                value = payload.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()[:400]
                if isinstance(value, (dict, list)):
                    return json.dumps(value, ensure_ascii=False)[:400]
    except ValueError:
        pass
    return response.text[:400]


def cartesia_tts(text, out_path, retries=2):
    url = "https://api.cartesia.ai/tts/bytes"
    headers = {
        "Authorization": f"Bearer {config.CARTESIA_API_KEY}",
        "Cartesia-Version": config.CARTESIA_VERSION,
        "Content-Type": "application/json",
    }
    body = {
        "model_id": config.CARTESIA_MODEL_ID,
        "transcript": text,
        "voice": config.CARTESIA_VOICE_ID,
        "language": config.VOICE_LANGUAGE,
        "output_format": {
            "container": "wav",
            "encoding": "pcm_s16le",
            "sample_rate": 44100,
        },
    }

    last_error = "Cartesia se audio nahi mila."
    for attempt in range(1, retries + 1):
        try:
            response = requests.post(url, headers=headers, json=body, timeout=180)
        except requests.RequestException as exc:
            last_error = f"Network error: {exc}"
            time.sleep(2 * attempt)
            continue

        content_type = (response.headers.get("content-type") or "").lower()
        if response.status_code == 200 and response.content and "json" not in content_type and "text" not in content_type:
            Path(out_path).write_bytes(response.content)
            return Path(out_path)

        last_error = f"Cartesia error {response.status_code}: {_error_text(response)}"
        if response.status_code in (400, 401, 402, 403, 422):
            break
        if attempt < retries:
            time.sleep(2 * attempt)

    raise VoiceError(last_error)


def elevenlabs_tts(text, out_path, retries=2):
    voice_id = config.ELEVENLABS_VOICE_ID
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": config.ELEVENLABS_API_KEY,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    body = {"text": text, "model_id": config.ELEVENLABS_MODEL_ID}
    params = {"output_format": "mp3_44100_128"}

    last_error = "ElevenLabs se audio nahi mila."
    for attempt in range(1, retries + 1):
        try:
            response = requests.post(url, headers=headers, params=params, json=body, timeout=180)
        except requests.RequestException as exc:
            last_error = f"Network error: {exc}"
            time.sleep(2 * attempt)
            continue

        if response.status_code == 200 and response.content:
            Path(out_path).write_bytes(response.content)
            return Path(out_path)

        last_error = f"ElevenLabs error {response.status_code}: {_error_text(response)}"
        if response.status_code in (400, 401, 402, 403, 404, 422):
            break
        if attempt < retries:
            time.sleep(2 * attempt)

    raise VoiceError(last_error)


def generate_voice(text, out_base_path):
    providers = config.voice_providers_available()
    if not providers:
        raise VoiceError(
            "Koi voice provider set nahi hai. .env mein CARTESIA_API_KEY + CARTESIA_VOICE_ID "
            "ya ELEVENLABS_API_KEY + ELEVENLABS_VOICE_ID bharo."
        )

    out_base_path = Path(out_base_path)
    out_base_path.parent.mkdir(parents=True, exist_ok=True)
    errors = []

    for provider in providers:
        if provider == "cartesia":
            target = out_base_path.with_suffix(".wav")
            try:
                cartesia_tts(text, target)
                return target, "cartesia"
            except VoiceError as exc:
                errors.append(str(exc))
        elif provider == "elevenlabs":
            target = out_base_path.with_suffix(".mp3")
            try:
                elevenlabs_tts(text, target)
                return target, "elevenlabs"
            except VoiceError as exc:
                errors.append(str(exc))

    raise VoiceError(" | ".join(errors) or "Voice generate nahi hui.")
