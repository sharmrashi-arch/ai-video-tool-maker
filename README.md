# AI Video Tool Maker — AI Reel Studio

Ek prompt ya ready-made JSON script se **50–60 second ki vertical (9:16, 1080×1920) Hindi reel video** banane wala local web app.

Prompt likho → Gemini Hindi script + scene image prompts banata hai → Cloudflare FLUX images → Cartesia / ElevenLabs Hindi voiceover → timed Hindi captions → FFmpeg final MP4 render. Saara kaam tumhare computer par hota hai; API keys sirf `.env` file mein rehti hain.

---

## Features

- **Prompt mode** — koi bhi Hindi idea likho (horror, story, mythology, motivational, 3D, documentary) aur poori video ban jati hai
- **JSON mode** — apna ready script (`scenes` list) paste karo; Gemini ki zaroorat nahi
- **7 visual styles** — Auto, Horror/Suspense, Story Telling, Cinematic 3D, Mythology, Motivational, Documentary
- **Hindi voiceover** — Cartesia (primary) + ElevenLabs (fallback), auto-fit timing 50–60 sec
- **Hindi captions** — Devanagari font (Mukta / Noto Sans Devanagari / Hind) ke saath styled caption overlays
- **Ken Burns motion** — har scene par zoom / pan / tilt effect
- **Same-video edit (prompt se)** — video ban jaane ke baad edit prompt likho (jaise "Scene 3 ki image aur scary karo"); script sirf requested hisse mein update hoti hai aur **sirf badle hue scenes** dobara render hote hain (unchanged images, voice aur clips reuse hote hain)
- **Ready-to-post metadata** — ek click par video ke hisaab se heading, caption, description, keywords aur hashtags, copy buttons ke sath
- **Live progress UI** — step-by-step progress, scene thumbnails, final video player + MP4 download
- **Zero-key self-test** — `selftest.py` bina API keys ke render pipeline check karta hai

## Pipeline

```
Prompt / JSON
   │
   ▼
1. Script       (Gemini)                       → script.json
   │
   ▼
2. Images       (Cloudflare Workers AI – FLUX) → images/img_01.jpg …
   │
   ▼
3. Voiceover    (Cartesia → ElevenLabs)        → audio/voice_01.wav …
   │
   ▼
4. Captions     (Pillow)                       → captions/cap_01_01.png …
   │
   ▼
5. Render       (FFmpeg: zoompan + overlay)    → clips/scene_01.mp4 …
   │
   ▼
final.mp4  (outputs/<job_id>/final.mp4)
```

## Tech Stack

| Layer     | Tool |
|-----------|------|
| Backend   | Python + Flask |
| Script    | Google Gemini API |
| Images    | Cloudflare Workers AI (FLUX schnell) |
| Voice     | Cartesia TTS (primary), ElevenLabs (fallback) |
| Captions  | Pillow (PNG overlays) |
| Video     | FFmpeg (via `imageio-ffmpeg`) |
| Frontend  | Vanilla HTML / CSS / JS |

---

## Setup

### 1. Requirements

- Python 3.10+ (Windows / macOS / Linux)
- Internet connection (API calls ke liye)

### 2. Install & Run (Windows — one click)

```
run.bat
```

Ye pehli baar `.venv` banata hai, dependencies install karta hai, phir app start karta hai aur browser khud `http://127.0.0.1:5000` par khul jata hai.

### Manual install

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

### 3. API Keys (`.env`)

`.env.example` ko copy karke `.env` banao aur keys bharo:

| Variable | Kahan se milegi | Kis liye |
|----------|------------------|----------|
| `GEMINI_API_KEY` | https://aistudio.google.com → Get API key | Script generation (prompt mode) |
| `CF_ACCOUNT_ID` + `CF_API_TOKEN` | Cloudflare Dashboard → Workers & Pages → Account ID; API Token (Workers AI permission) | Scene images (FLUX) |
| `CARTESIA_API_KEY` + `CARTESIA_VOICE_ID` | https://play.cartesia.ai → API Keys / Voices | Hindi voiceover (primary) |
| `ELEVENLABS_API_KEY` + `ELEVENLABS_VOICE_ID` | https://elevenlabs.io → Developers | Hindi voiceover (fallback, optional) |

Keys bharne ke baad app ko **restart** karo. Header ke chips (Gemini / Cloudflare / Voice) batate hain ki kaunsi key set hai.

**Tested Hindi voices (Cartesia):**
- **Siya** — `4459a9a5-69d6-4680-b970-e13dc51845b6` (expressive storytelling, female — default)
- **Anuj** — `7e8cb11d-37af-476b-ab8f-25da99b18644` (expressive male, storytelling)

> **JSON mode** mein sirf Cloudflare + Voice keys chahiye — Gemini ki zaroorat nahi.

### 4. Optional settings (`.env` mein)

| Variable | Default | Matlab |
|----------|---------|--------|
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Script wala Gemini model (fallbacks code mein hain) |
| `VIDEO_FPS` | `30` | Output video FPS |
| `VIDEO_SCENES` | `10` | Prompt mode mein kitne scenes (3–15) |
| `VOICE_LANGUAGE` | `hi` | TTS language code |
| `CAPTION_FONT` | auto | Apna `.ttf` font path |
| `CF_IMAGE_MODEL` | `@cf/black-forest-labs/flux-1-schnell` | Workers AI image model |
| `CF_IMAGE_STEPS` | `4` | FLUX steps (1–8) |
| `CARTESIA_MODEL_ID` | `sonic-3.6` | Cartesia model |
| `ELEVENLABS_MODEL_ID` | `eleven_multilingual_v2` | ElevenLabs model |
| `PORT` | `5000` | Local server port |
| `NO_BROWSER` | `0` | `1` karne par browser auto-open nahi hoga |

---

## Usage

1. App kholo → prompt likho (ya example chip / **{ } JSON example** button dabao)
2. Visual style chuno
3. **Video banao** dabao (ya `Ctrl+Enter`)
4. Progress dekho → **Download MP4**

Output file: `outputs/<job_id>/final.mp4` (sath mein script, images, audio, captions, `manifest.json` reuse-tracking aur `metadata.json` bhi save hote hain).

### Same video ko edit karna (prompt se)

Video final hone ke baad **"Isi video mein change karna hai?"** box mein edit prompt likho aur **Yahi video edit karo** dabao:

- Gemini sirf tumhare request wale hisse ko badalta hai — baaki scenes, narration aur prompts word-for-word same rehte hain
- Unchanged scenes ke images, voice aur rendered clips reuse hote hain (SHA-1 hash verified), sirf badle hue scenes dobara bante hain
- Wahi `final.mp4` update hota hai aur **"Kya badla"** summary dikhti hai

Edit prompt examples: `Scene 3 ki image aur dark aur scary karo`, `Title badal do`, `Ek naya scene add karo`, `Scene 5 mein ladki ke haath mein purana lantern add karo`

### Caption, heading, keywords aur description

Final video ke niche **📝 Generate karo** button dabao — video ki script ke hisaab se ready metadata milti hai:

- **Heading** — catchy title (max 60 chars)
- **Caption** — 2-3 line post caption
- **Description** — story setup (bina twist spoil kiye) + call to action
- **Keywords** — 12-16 SEO keywords
- **Hashtags** — 12-16 relevant hashtags

Har field ka alag **Copy** button hai, aur **Sab ek sath copy karo** se poora bundle copy ho jata hai.

### API endpoints

| Method | Route | Kaam |
|--------|-------|------|
| GET | `/api/config` | Keys status + styles + scene defaults |
| POST | `/api/generate` | Naya video job shuru karo |
| GET | `/api/job/<job_id>` | Job progress / result / metadata |
| POST | `/api/job/<job_id>/edit` | Same video ko prompt se edit karo (`{ "instruction": "..." }`) |
| POST | `/api/job/<job_id>/metadata` | Caption / heading / keywords / description banao |

### JSON input format

```json
{
  "title": "Chhat Par Aurat",
  "style": "horror",
  "character_description": "a young Indian woman Meera with long black hair...",
  "scenes": [
    { "narration": "रात के ठीक दो बजे ...", "image_prompt": "English image prompt..." }
  ]
}
```

`scenes` list mein har item ke liye `narration` (Hindi) zaroori hai; `image_prompt` na ho to fallback prompt use hota hai. Max 15 scenes.

---

## Project Structure

```
ai-video-tool/
├── app.py            # Flask server + job API + static file serving
├── pipeline.py       # Poora orchestration (script → images → voice → captions → render)
├── script_gen.py     # Gemini script generation + JSON normalizer + style guides
├── images.py         # Cloudflare Workers AI FLUX image generation
├── voice.py          # Cartesia / ElevenLabs TTS with fallback
├── captions.py       # Caption chunking, timing, PNG rendering (Pillow)
├── video.py          # FFmpeg helpers: normalize, speed, zoompan, overlay, concat
├── config.py         # .env loading + all settings
├── selftest.py       # Bina API keys ke render pipeline ka self-test
├── templates/
│   └── index.html    # UI
├── static/
│   ├── app.js        # Frontend logic (polling, progress, examples)
│   └── style.css     # UI styling
├── assets/fonts/     # Hindi caption fonts (.ttf)
├── .env.example      # Template for keys
├── requirements.txt
└── run.bat           # One-click Windows launcher
```

## Self-test (bina keys)

```powershell
.\.venv\Scripts\python.exe selftest.py
```

Dummy images + tone audio + Hindi captions se 2-scene test video banata hai: `outputs/_selftest/final.mp4`. Agar `SELFTEST OK` aaye to FFmpeg, fonts aur captions sahi kaam kar rahe hain.

## Security

- `.env` `.gitignore` mein hai — keys kabhi repo mein commit nahi hoti
- Frontend (browser JS) ko keys kabhi nahi milti; `/api/config` sirf `true/false` status bhjeta hai
- API calls sab backend (Python) se hoti hain
- `.env` ko kisi ke sath share mat karo aur GitHub par kabhi push mat karo

## Progress Log

- [x] Base app + UI + pipeline code
- [x] Fonts + FFmpeg self-test pass (`SELFTEST OK`)
- [x] Gemini script generation verified (primary: `gemini-3.5-flash-lite`)
- [x] Cartesia Hindi voiceover verified (voice: Siya, `hi`)
- [x] Cloudflare FLUX image generation verified (`@cf/black-forest-labs/flux-1-schnell`, 4 steps)
- [x] Full end-to-end video generation verified — 10 scenes → 53.7 sec 1080×1920 MP4 in ~2.5 min (script → images → voice → captions → render)
- [x] Same-video edit via prompt verified — selective reuse (image-only edit ~15 sec; 9/10 clips reused)
- [x] Social metadata generator verified — heading, caption, description, keywords, hashtags
- [x] Browser UI verified — empty state, job view and done box ab sirf zaroorat par dikhte hain (`[hidden]` CSS fix)
