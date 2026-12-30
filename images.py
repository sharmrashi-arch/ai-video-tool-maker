import base64
import time
from pathlib import Path

import requests

import config


class ImageGenError(RuntimeError):
    pass


def _endpoint():
    return (
        f"https://api.cloudflare.com/client/v4/accounts/{config.CF_ACCOUNT_ID}"
        f"/ai/run/{config.CF_IMAGE_MODEL}"
    )


def _error_from(payload, fallback):
    errors = payload.get("errors") if isinstance(payload, dict) else None
    if isinstance(errors, list) and errors:
        parts = []
        for item in errors:
            if isinstance(item, dict):
                msg = item.get("message") or str(item)
                code = item.get("code")
                parts.append(f"{msg} (code {code})" if code else msg)
            else:
                parts.append(str(item))
        return "; ".join(parts)
    return fallback


def generate_image(prompt, out_path, retries=3):
    if not (config.CF_ACCOUNT_ID and config.CF_API_TOKEN):
        raise ImageGenError("CF_ACCOUNT_ID ya CF_API_TOKEN .env mein set nahi hai.")

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    headers = {
        "Authorization": f"Bearer {config.CF_API_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {"prompt": (prompt or "")[:2048], "steps": config.CF_STEPS}
    last_error = "Image generate nahi hui."

    for attempt in range(1, retries + 1):
        try:
            response = requests.post(_endpoint(), headers=headers, json=payload, timeout=120)
        except requests.RequestException as exc:
            last_error = f"Network error: {exc}"
            time.sleep(2 * attempt)
            continue

        data = {}
        try:
            data = response.json()
        except ValueError:
            pass

        if response.status_code == 200 and data.get("success"):
            image_b64 = (data.get("result") or {}).get("image")
            if image_b64:
                out_path.write_bytes(base64.b64decode(image_b64))
                return out_path
            last_error = "Cloudflare ke jawab mein image nahi mili."
        else:
            last_error = _error_from(data, response.text[:300] or f"HTTP {response.status_code}")
            last_error = f"Cloudflare error {response.status_code}: {last_error}"
            if response.status_code in (400, 401, 403):
                break

        if attempt < retries:
            time.sleep(2 * attempt)

    raise ImageGenError(last_error)
