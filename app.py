import os
import threading
import time
import traceback
import uuid
import webbrowser

from flask import Flask, jsonify, render_template, request, send_from_directory

import config
import pipeline
import script_gen

app = Flask(__name__)
JOBS = {}
JOBS_LOCK = threading.Lock()

PUBLIC_FIELDS = (
    "id", "status", "step", "progress", "message", "error", "title",
    "video_url", "images", "duration", "script", "provider", "created_at",
)


def _public_job(job):
    return {key: job[key] for key in PUBLIC_FIELDS if key in job}


def _make_updater(job_id):
    def update(**fields):
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id].update(fields)
                JOBS[job_id]["updated_at"] = time.time()
    return update


def _worker(job_id, raw_text, style):
    update = _make_updater(job_id)
    try:
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "running"
        pipeline.run_job(job_id, raw_text, style, update)
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "done"
            JOBS[job_id]["step"] = "done"
            JOBS[job_id]["progress"] = 100
    except Exception as exc:
        traceback.print_exc()
        with JOBS_LOCK:
            JOBS[job_id]["status"] = "error"
            JOBS[job_id]["error"] = str(exc)
            JOBS[job_id]["message"] = "Kuch galat ho gaya"


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/config")
def api_config():
    return jsonify({
        "gemini": bool(config.GEMINI_API_KEY),
        "gemini_model": config.GEMINI_MODEL,
        "cloudflare": bool(config.CF_ACCOUNT_ID and config.CF_API_TOKEN),
        "voice_providers": config.voice_providers_available(),
        "font": bool(config.caption_font_path()),
        "styles": [{"id": key, "label": value["label"]} for key, value in script_gen.STYLES.items()],
        "default_scenes": config.DEFAULT_SCENES,
    })


@app.post("/api/generate")
def api_generate():
    data = request.get_json(silent=True) or {}
    raw = (data.get("prompt") or "").strip()
    style = (data.get("style") or "auto").strip()
    if not raw:
        return jsonify({"error": "Prompt ya JSON likho."}), 400

    try:
        kind, _ = pipeline.parse_prompt_input(raw, style)
    except Exception as exc:
        return jsonify({"error": str(exc)}), 400

    missing = config.missing_keys(needs_gemini=(kind == "topic"))
    if missing:
        return jsonify({
            "error": "Keys missing hain: " + ", ".join(missing) + ". .env file mein bharo aur app restart karo."
        }), 400

    job_id = uuid.uuid4().hex[:10]
    with JOBS_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "status": "queued",
            "step": "queued",
            "progress": 0,
            "message": "Job shuru ho raha hai...",
            "images": [],
            "created_at": time.time(),
        }
    threading.Thread(target=_worker, args=(job_id, raw, style), daemon=True).start()
    return jsonify({"job_id": job_id})


@app.get("/api/job/<job_id>")
def api_job(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return jsonify({"error": "Job nahi mila."}), 404
        return jsonify(_public_job(job))


@app.get("/outputs/<job_id>/<path:filename>")
def output_file(job_id, filename):
    directory = config.OUTPUTS_DIR / job_id
    response = send_from_directory(str(directory), filename)
    if filename.lower().endswith(".mp4"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _print_banner():
    providers = ", ".join(config.voice_providers_available()) or "koi nahi"
    print("=" * 56)
    print("  AI Reel Studio")
    print("  http://127.0.0.1:5000")
    print(f"  Gemini: {'set' if config.GEMINI_API_KEY else 'MISSING'} ({config.GEMINI_MODEL})")
    print(f"  Cloudflare: {'set' if config.CF_ACCOUNT_ID and config.CF_API_TOKEN else 'MISSING'}")
    print(f"  Voice providers: {providers}")
    print(f"  Caption font: {config.caption_font_path() or 'MISSING'}")
    print("=" * 56)
    print("  Keys .env mein bharo, phir app restart karo.")


if __name__ == "__main__":
    _print_banner()
    port = int(os.getenv("PORT", "5000") or 5000)
    if os.getenv("NO_BROWSER") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
