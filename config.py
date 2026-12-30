import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

OUTPUTS_DIR = BASE_DIR / "outputs"
FONTS_DIR = BASE_DIR / "assets" / "fonts"
OUTPUTS_DIR.mkdir(exist_ok=True)

# ---------- Gemini (script) ----------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.6-flash"
GEMINI_FALLBACK_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

# ---------- Cloudflare Workers AI (images) ----------
CF_ACCOUNT_ID = os.getenv("CF_ACCOUNT_ID", "").strip()
CF_API_TOKEN = os.getenv("CF_API_TOKEN", "").strip()
CF_IMAGE_MODEL = os.getenv("CF_IMAGE_MODEL", "").strip() or "@cf/black-forest-labs/flux-1-schnell"
try:
    CF_STEPS = max(1, min(8, int(os.getenv("CF_IMAGE_STEPS", "4") or 4)))
except ValueError:
    CF_STEPS = 4

# ---------- Cartesia (voice - primary) ----------
CARTESIA_API_KEY = os.getenv("CARTESIA_API_KEY", "").strip()
CARTESIA_VOICE_ID = os.getenv("CARTESIA_VOICE_ID", "").strip()
CARTESIA_MODEL_ID = os.getenv("CARTESIA_MODEL_ID", "").strip() or "sonic-3.6"
CARTESIA_VERSION = os.getenv("CARTESIA_VERSION", "").strip() or "2026-08-14"

# ---------- ElevenLabs (voice - fallback) ----------
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "").strip()
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
ELEVENLABS_MODEL_ID = os.getenv("ELEVENLABS_MODEL_ID", "").strip() or "eleven_multilingual_v2"

VOICE_LANGUAGE = os.getenv("VOICE_LANGUAGE", "").strip() or "hi"

# ---------- Video ----------
try:
    FPS = int(os.getenv("VIDEO_FPS", "30") or 30)
except ValueError:
    FPS = 30
try:
    DEFAULT_SCENES = max(3, min(15, int(os.getenv("VIDEO_SCENES", "10") or 10)))
except ValueError:
    DEFAULT_SCENES = 10

WIDTH = 1080
HEIGHT = 1920
TARGET_MIN = 50.0
TARGET_MAX = 60.0
TARGET_TOTAL = 56.0

FONT_CANDIDATES = [
    os.getenv("CAPTION_FONT", "").strip(),
    str(FONTS_DIR / "Mukta-ExtraBold.ttf"),
    str(FONTS_DIR / "NotoSansDevanagari-Bold.ttf"),
    str(FONTS_DIR / "Hind-Bold.ttf"),
    r"C:\Windows\Fonts\NirmalaB.ttf",
    r"C:\Windows\Fonts\Nirmala.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def caption_font_path():
    for candidate in FONT_CANDIDATES:
        if candidate and Path(candidate).is_file():
            return candidate
    for font in sorted(FONTS_DIR.glob("*.ttf")):
        return str(font)
    return None


def voice_providers_available():
    providers = []
    if CARTESIA_API_KEY and CARTESIA_VOICE_ID:
        providers.append("cartesia")
    if ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID:
        providers.append("elevenlabs")
    return providers


def missing_keys(needs_gemini=True):
    missing = []
    if needs_gemini and not GEMINI_API_KEY:
        missing.append("GEMINI_API_KEY")
    if not (CF_ACCOUNT_ID and CF_API_TOKEN):
        missing.append("CF_ACCOUNT_ID + CF_API_TOKEN")
    if not voice_providers_available():
        missing.append("CARTESIA (key + voice id) ya ELEVENLABS (key + voice id)")
    return missing
