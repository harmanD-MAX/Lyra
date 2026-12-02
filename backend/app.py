import os
# memory settings
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
os.environ.setdefault("RVC_CUDA_GRAPH", "0")

import time
import json
import shutil
import subprocess
import threading
import asyncio
import traceback
import re
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Optional
from dotenv import load_dotenv

logger = logging.getLogger("lyra_app")

# Load environment variables from .env
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query, Request, Response
from starlette.datastructures import UploadFile as StarletteUploadFile  # what form uploads arrive as
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from jobs import job_manager
import auth
import d1_db
import audio_processor
import r2_storage
import engines
import resources
import separation
import studio_pipeline
import voices
import reel_studio
import full_song
import ace_voice
import helper_bridge

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")

# Auto-detect Google Drive in Colab if mounted
DRIVE_BASE = "/content/drive/MyDrive"
if os.path.isdir(DRIVE_BASE):
    if os.path.isdir(os.path.join(DRIVE_BASE, "ysra-songs")):
        DEFAULT_OUTPUTS_DIR = os.path.join(DRIVE_BASE, "ysra-songs")
    else:
        DEFAULT_OUTPUTS_DIR = os.path.join(DRIVE_BASE, "lyra-songs")
    os.makedirs(DEFAULT_OUTPUTS_DIR, exist_ok=True)
else:
    DEFAULT_OUTPUTS_DIR = os.path.join(BASE_DIR, "outputs")

OUTPUTS_DIR = os.environ.get("LYRA_OUTPUTS_DIR", DEFAULT_OUTPUTS_DIR)
MODELS_DIR = os.path.join(BASE_DIR, "models", "arijit_singh")

os.makedirs(UPLOADS_DIR, exist_ok=True)
os.makedirs(OUTPUTS_DIR, exist_ok=True)
os.makedirs(MODELS_DIR, exist_ok=True)

app = FastAPI(
    title="Lyra Audio Engine API",
    description="High-fidelity neural vocal timbre studio & audio remastering engine powered by Demucs v4 and RVC v2.",
    version="2.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_scan_jobs():
    job_manager._load()
    job_manager.sync_cloud_catalog()
    try:
        d1_db.init_schema()
    except Exception as e:
        logger.error(f"D1 init error: {e}")

    if os.path.exists(OUTPUTS_DIR):
        for name in os.listdir(OUTPUTS_DIR):
            job_dir = os.path.join(OUTPUTS_DIR, name)
            if not os.path.isdir(job_dir):
                continue

            existing = job_manager._jobs.get(name)

            # Check if meta.json exists inside the job directory
            meta_file = os.path.join(job_dir, "meta.json")
            saved_meta = None
            if os.path.exists(meta_file):
                try:
                    with open(meta_file, "r") as f:
                        saved_meta = json.load(f)
                except Exception:
                    saved_meta = None

            if existing and existing.get("status") == "completed":
                ext_res = existing.get("results") or {}
                ext_title = ext_res.get("title") or existing.get("metadata", {}).get("title") or ""
                if ext_title and not ext_title.startswith("Song Conversion (") and "Bigg Boss" not in ext_title and ext_res.get("singer"):
                    continue

            saved_res = (saved_meta.get("results") or {}) if isinstance(saved_meta, dict) else {}
            exist_res = (existing.get("results") or {}) if isinstance(existing, dict) else {}
            exist_meta = (existing.get("metadata") or {}) if isinstance(existing, dict) else {}

            master_wav = os.path.join(job_dir, "master_remastered.wav")
            master_mp3 = os.path.join(job_dir, "master_remastered.mp3")
            is_cloud_saved = bool(saved_res.get("saved_to_cloud") or exist_res.get("saved_to_cloud"))

            has_master = os.path.exists(master_mp3) or os.path.exists(master_wav) or is_cloud_saved

            vocal_wav = None
            for candidate in ["arijit_vocals.wav", "vocal_processed.wav", "vocals.wav"]:
                p = os.path.join(job_dir, candidate)
                if os.path.exists(p):
                    vocal_wav = p
                    break

            if has_master:
                has_inst = os.path.exists(os.path.join(job_dir, "instrumental.wav")) or os.path.exists(os.path.join(job_dir, "accompaniment.wav"))
                has_orig_vocal = os.path.exists(os.path.join(job_dir, "vocals.wav"))

                # Determine model_name and singer
                model_name = (saved_meta.get("model_name") if saved_meta else None) or \
                             exist_meta.get("model_name") or \
                             exist_res.get("model_name") or \
                             "arijit_singh"
                model_info = audio_processor.AVAILABLE_MODELS.get(model_name, audio_processor.AVAILABLE_MODELS.get("arijit_singh", {"name": "Arijit Singh"}))
                singer_name = (saved_meta.get("singer") if saved_meta else None) or \
                              exist_res.get("singer") or \
                              model_info.get("name", "Arijit Singh")

                # Determine real song title
                real_title = None
                if saved_meta and saved_meta.get("title") and "Bigg Boss" not in saved_meta.get("title", ""):
                    real_title = saved_meta["title"]
                elif existing:
                    cand = exist_res.get("title") or exist_meta.get("title") or exist_meta.get("filename")
                    if cand and not str(cand).startswith("Song Conversion (") and "Bigg Boss" not in str(cand):
                        real_title = cand
                    elif exist_meta.get("youtube_url"):
                        real_title = f"YouTube Track ({singer_name} Version)"
                    elif exist_meta.get("spotify_url"):
                        real_title = f"Spotify Track ({singer_name} Version)"

                if not real_title or real_title.startswith("Song Conversion (") or "Bigg Boss" in str(real_title):
                    real_title = f"Studio Track {name[:6]} ({singer_name} Version)"

                thumbnail = (saved_meta.get("thumbnail") if saved_meta else None) or \
                            exist_res.get("thumbnail") or \
                            ""

                uploader = (saved_meta.get("uploader") if saved_meta else None) or \
                           exist_res.get("uploader") or \
                           "AI Studio"

                cloud_master_url = saved_res.get("cloud_master_3d_url") or exist_res.get("cloud_master_3d_url")

                job_manager._jobs[name] = {
                    "id": name,
                    "status": "completed",
                    "progress": 100,
                    "message": f"Completed with authentic {singer_name} diction & pitch lock",
                    "created_at": existing.get("created_at") if existing else (os.path.getctime(master_mp3) if os.path.exists(master_mp3) else (os.path.getctime(master_wav) if os.path.exists(master_wav) else time.time())),
                    "updated_at": existing.get("updated_at") if existing else (os.path.getmtime(master_mp3) if os.path.exists(master_mp3) else (os.path.getmtime(master_wav) if os.path.exists(master_wav) else time.time())),
                    "metadata": {
                        "title": real_title,
                        "model_name": model_name,
                        "singer_name": singer_name,
                        **exist_meta
                    },
                    "results": {
                        "title": real_title,
                        "thumbnail": thumbnail,
                        "duration": (saved_meta.get("duration") if saved_meta else None) or exist_res.get("duration") or 52.8,
                        "uploader": uploader,
                        "singer": singer_name,
                        "model_name": model_name,
                        "saved_to_cloud": is_cloud_saved,
                        "cloud_master_3d_url": cloud_master_url,
                        "input_audio": f"/api/audio/{name}/input",
                        "vocals_original": f"/api/audio/{name}/vocal_original" if has_orig_vocal else "",
                        "instrumental": f"/api/audio/{name}/instrumental" if has_inst else "",
                        "vocals_arijit": f"/api/audio/{name}/vocal_arijit",
                        "vocals_converted": f"/api/audio/{name}/vocal_arijit",
                        "master_remastered_wav": f"/api/audio/{name}/master_wav",
                        "master_remastered_mp3": f"/api/audio/{name}/master_mp3",
                        "settings": {
                            "model_name": model_name,
                            "singer_name": singer_name,
                            "pitch_shift": 0,
                            "f0_method": "rmvpe",
                            "index_rate": 0.28,
                            "protect": 0.50,
                            "vocal_gain_db": 0.0,
                            "inst_gain_db": 0.0,
                            "reverb_amount": 0.0,
                            "echo_amount": 0.0,
                            "master_profile": "clean_natural"
                        }
                    },
                    "error": None,
                    "logs": existing.get("logs", ["Synthesis completed successfully"]) if existing else ["Synthesis completed successfully"]
                }

    # Persist the preserved metadata
    job_manager._save()


def get_drive_target_dir() -> Optional[str]:
    """Returns the Google Drive directory where songs are saved, or None if Drive is not mounted."""
    candidates = [
        os.environ.get("LYRA_DRIVE_DIR"),
        "/content/drive/MyDrive/lyra-songs",
        "/content/drive/MyDrive/ysra-songs",
    ]
    for c in candidates:
        if c and os.path.isdir(c):
            return c
    if os.path.isdir("/content/drive/MyDrive"):
        p = "/content/drive/MyDrive/lyra-songs"
        os.makedirs(p, exist_ok=True)
        return p
    return None


def export_song_to_drive(job_id: str, job_dir: str, results: dict) -> Optional[str]:
    """
    Exports all audio stems for a song into a dedicated folder on Google Drive named after the song.
    Path: /content/drive/MyDrive/lyra-songs/<Sanitized Song Title>/
    Contains:
      - 01 - Master 3D (Spatial Remaster).mp3 / .wav
      - 02 - Master Natural Clean.mp3 / .wav
      - 03 - Lead Vocal (Polished AI Stem).mp3 / .wav
      - 04 - Backing Track (Instrumental Stem).mp3 / .wav
      - 05 - Original Input Vocal.mp3 / .wav
      - meta.json
      - analysis.json (if present)
    """
    drive_base = get_drive_target_dir()
    if not drive_base or not os.path.isdir(drive_base):
        return None

    title = results.get("title") or f"Lyra Track {job_id[:6]}"
    clean_title = re.sub(r'[\\/*?:"<>|]', "", title).strip()
    if not clean_title:
        clean_title = f"Track_{job_id[:6]}"

    song_folder = os.path.join(drive_base, clean_title)
    os.makedirs(song_folder, exist_ok=True)

    def _copy_stem(src_names: list, dst_name: str):
        for s in src_names:
            src_p = os.path.join(job_dir, s)
            if os.path.exists(src_p) and os.path.getsize(src_p) > 100:
                dst_p = os.path.join(song_folder, dst_name)
                if os.path.abspath(src_p) != os.path.abspath(dst_p):
                    try:
                        if os.path.exists(dst_p):
                            os.remove(dst_p)
                        try:
                            os.link(src_p, dst_p)
                        except Exception:
                            shutil.copy2(src_p, dst_p)
                    except Exception as e:
                        logger.warning(f"Could not copy {s} to drive: {e}")
                return

    # 1. Master 3D
    _copy_stem(["master_remastered.mp3", "master_3d.mp3"], "01 - Master 3D (Spatial Remaster).mp3")
    _copy_stem(["master_remastered.wav"], "01 - Master 3D (Lossless 24-bit).wav")

    # 2. Master Clean Natural
    _copy_stem(["master_clean.mp3", "master_natural_clean.mp3"], "02 - Master Natural Clean.mp3")
    _copy_stem(["master_clean.wav", "master_natural_clean.wav"], "02 - Master Natural Clean.wav")

    # 3. Lead Vocal AI
    _copy_stem(["vocal_processed.wav", "arijit_vocals.wav", "vocals_converted.wav", "vocals_polished.wav"], "03 - Lead Vocal (Polished AI Stem).wav")
    _copy_stem(["vocal_processed.mp3", "arijit_vocals.mp3", "vocals_converted.mp3"], "03 - Lead Vocal (Polished AI Stem).mp3")

    # 4. Backing Track / Instrumental
    _copy_stem(["accompaniment.wav", "instrumental.wav", "guide/accompaniment.wav"], "04 - Backing Track (Instrumental Stem).wav")
    _copy_stem(["accompaniment.mp3", "instrumental.mp3"], "04 - Backing Track (Instrumental Stem).mp3")

    # 5. Original Input Vocal
    _copy_stem(["vocals.wav", "vocals_original.wav", "input_audio.wav"], "05 - Original Input Vocal.wav")
    _copy_stem(["vocals.mp3", "vocals_original.mp3"], "05 - Original Input Vocal.mp3")

    # 6. Additional DAW stems if available
    daw_stems_dir = os.path.join(job_dir, "stems")
    if os.path.isdir(daw_stems_dir):
        drive_daw_dir = os.path.join(song_folder, "daw_stems")
        os.makedirs(drive_daw_dir, exist_ok=True)
        for s in os.listdir(daw_stems_dir):
            sp = os.path.join(daw_stems_dir, s)
            dp = os.path.join(drive_daw_dir, s)
            if os.path.isfile(sp) and os.path.abspath(sp) != os.path.abspath(dp):
                try:
                    if os.path.exists(dp):
                        os.remove(dp)
                    try:
                        os.link(sp, dp)
                    except Exception:
                        shutil.copy2(sp, dp)
                except Exception:
                    pass

    # 7. Metadata JSON
    try:
        with open(os.path.join(song_folder, "meta.json"), "w") as f:
            json.dump({
                "id": job_id,
                "title": title,
                "drive_folder": song_folder,
                "exported_at": time.time(),
                "results": results
            }, f, indent=2)
    except Exception as e:
        logger.warning(f"Could not save meta.json to drive: {e}")

    # Copy analysis if present
    analysis_src = os.path.join(job_dir, "analysis.json")
    if os.path.exists(analysis_src):
        try:
            shutil.copy2(analysis_src, os.path.join(song_folder, "analysis.json"))
        except Exception:
            pass

    logger.info(f"Successfully exported song stems to Google Drive: {song_folder}")
    return song_folder


def _require_user(request: Request) -> Optional[str]:
    """Returns the signed-in user's id, or None when accounts are disabled."""
    if not auth.is_auth_enabled():
        return None
    user_id = auth.current_user_id(request)
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign in with Google to continue")
    return user_id


@app.get("/api/auth/config")
async def auth_config():
    enabled = auth.is_auth_enabled()
    return {"enabled": enabled, "firebase": auth.FIREBASE_CONFIG if enabled else None}


@app.post("/api/auth/firebase")
async def auth_firebase(request: Request):
    if not auth.is_auth_enabled():
        raise HTTPException(status_code=503, detail="Google sign-in is not configured")
    body = await request.json()
    id_token = body.get("id_token")
    if not id_token:
        raise HTTPException(status_code=400, detail="Missing sign-in token")
    try:
        account = await asyncio.to_thread(auth.verify_firebase_token, id_token)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    try:
        user = await asyncio.to_thread(
            d1_db.upsert_user, account["id"], account["email"], account["name"], account["picture"]
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Could not save account: {e}")
    response = JSONResponse(content={"user": user})
    response.set_cookie(
        auth.SESSION_COOKIE,
        auth.create_session_token(user["id"]),
        max_age=auth.SESSION_TTL,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https",
    )
    return response


@app.get("/api/auth/me")
async def auth_me(request: Request):
    user_id = auth.current_user_id(request) if auth.is_auth_enabled() else None
    if not user_id:
        return {"user": None}
    user = await asyncio.to_thread(d1_db.get_user, user_id)
    return {"user": user}


@app.post("/api/auth/logout")
async def auth_logout():
    response = JSONResponse(content={"status": "signed_out"})
    response.delete_cookie(auth.SESSION_COOKIE)
    return response


# Multi-user concurrency & cancellation tracking
CANCELLED_JOB_IDS = set()
CANCELLED_JOBS_LOCK = threading.Lock()

class JobCancelledError(BaseException):
    """Raised to immediately abort a running job thread when cancelled by the user."""
    pass

# run one synthesis at a time on small gpus to avoid oom
MAX_CONCURRENT_WORKERS = int(os.environ.get("LYRA_MAX_WORKERS", "1" if (resources.LITE or resources.ram_gb() <= 16.5) else "3"))
JOB_EXECUTOR = ThreadPoolExecutor(max_workers=MAX_CONCURRENT_WORKERS, thread_name_prefix="lyra-job",
                                  initializer=resources.apply_worker_limits)


def run_pipeline(job_id: str, params: "studio_pipeline.JobParams"):
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)

    def progress_callback(progress: int, message: str):
        with CANCELLED_JOBS_LOCK:
            if job_id in CANCELLED_JOB_IDS:
                raise JobCancelledError(f"Job {job_id} cancelled by user")
        if not job_manager.get_job(job_id):
            raise JobCancelledError(f"Job {job_id} removed from queue")
        job_manager.update_job(job_id, progress=progress, message=message)

    try:
        with CANCELLED_JOBS_LOCK:
            if job_id in CANCELLED_JOB_IDS:
                raise JobCancelledError(f"Job {job_id} cancelled before start")
        job_manager.update_job(job_id, status="processing", progress=3, message="Job started...")
        out = studio_pipeline.run(job_dir, params, progress_callback)
        meta_info = out["meta"]
        target_name = out["target_name"]
        stem_urls = {name: f"/api/stems/{job_id}/{name}" for name in out["stems"]}

        results = {
            "title": f"{meta_info.get('title', 'Song')} ({target_name} Version)",
            "thumbnail": meta_info.get("thumbnail", ""),
            "duration": meta_info.get("duration", 0),
            "uploader": meta_info.get("uploader", ""),
            "singer": target_name,
            "model_name": params.model_name,
            "mode": params.mode,
            "input_audio": f"/api/audio/{job_id}/input",
            "vocals_original": f"/api/audio/{job_id}/vocal_original",
            "instrumental": f"/api/audio/{job_id}/instrumental" if out["stems"].get("accompaniment") or out["stems"].get("instrumental") else "",
            "vocals_arijit": f"/api/audio/{job_id}/vocal_arijit",
            "vocals_converted": f"/api/audio/{job_id}/vocal_converted",
            "master_remastered_wav": f"/api/audio/{job_id}/master_wav",
            "master_remastered_mp3": f"/api/audio/{job_id}/master_mp3",
            "master_clean_wav": f"/api/audio/{job_id}/master_clean_wav",
            "master_clean_mp3": f"/api/audio/{job_id}/master_clean_mp3",
            "stems": stem_urls,
            "stems_zip": f"/api/stems/{job_id}/all.zip",
            "midi": f"/api/midi/{job_id}" if out["midi"] else "",
            "analysis": out["analysis"],
            "engine": out["engine"],
            "engine_label": out["engine_label"],
            "engine_reason": out["engine_reason"],
            "separation_engine": out["separation_engine"],
            "autotune": out.get("autotune", False),
            "settings": params.to_dict(),
        }
        results["settings"]["singer_name"] = target_name

        # keep stems local for studio playback
        results["saved_to_cloud"] = False
        results["cloud_master_3d_url"] = ""

        try:
            drive_folder = export_song_to_drive(job_id, job_dir, results)
            if drive_folder:
                results["drive_folder"] = drive_folder
        except Exception as e:
            print("Could not export song stems to Google Drive:", e)

        job_manager.update_job(job_id, status="completed", progress=100,
                               message=f"{target_name} version finished!", results=results)
        try:
            with open(os.path.join(job_dir, "meta.json"), "w") as f:
                json.dump({
                    "id": job_id,
                    "title": results["title"],
                    "singer": target_name,
                    "model_name": params.model_name,
                    "thumbnail": results["thumbnail"],
                    "duration": results["duration"],
                    "uploader": results["uploader"],
                    "source_type": params.source_type,
                    "results": results
                }, f, indent=2)
        except Exception as err:
            print("Could not save job meta.json:", err)
        freed = resources.cleanup_job(job_dir)
        print(f"Job {job_id}: removed {freed:.0f} MB of temporary files")
    except JobCancelledError:
        print(f"[Lyra] Job {job_id} cancelled by user: terminating pipeline and purging files immediately.")
        with CANCELLED_JOBS_LOCK:
            CANCELLED_JOB_IDS.discard(job_id)
        if os.path.exists(job_dir):
            shutil.rmtree(job_dir, ignore_errors=True)
        job_manager.delete_job(job_id)
        try:
            audio_processor.unload_vc_cache()
        except Exception:
            pass
        audio_processor.clear_memory()
        return
    except BaseException as e:
        print(f"Error in job {job_id}: {traceback.format_exc()}")
        job_manager.update_job(job_id, status="error", error=str(e))
    finally:
        # free model weights between songs on small machines
        if resources.LITE or (0 < resources.ram_gb() <= 10.0):
            audio_processor.unload_vc_cache()
            audio_processor.clear_memory()


def _save_upload(upload: UploadFile, prefix: str) -> str:
    clean_base = os.path.basename(upload.filename or "audio").replace(" ", "_").replace("'", "").replace('"', "")
    dest = os.path.join(UPLOADS_DIR, f"{prefix}_{clean_base}")
    with open(dest, "wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)
    return dest


def _url_source(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    return "spotify" if ("spotify.com" in url or url.startswith("spotify:")) else "youtube"


@app.post("/api/convert")
async def start_conversion(
    request: Request,
    audio_file: Optional[UploadFile] = File(None),
    youtube_url: Optional[str] = Form(None),
    spotify_url: Optional[str] = Form(None),
    mode: str = Form("convert"),
    model_name: str = Form("arijit_singh"),
    engine: str = Form("auto"),
    pitch_shift: int = Form(0),
    f0_method: str = Form("rmvpe"),
    index_rate: Optional[float] = Form(None),
    protect: float = Form(0.33),
    vocal_gain_db: float = Form(0.0),
    inst_gain_db: float = Form(0.0),
    reverb_amount: float = Form(0.0),
    echo_amount: float = Form(0.0),
    warmth: float = Form(0.55),
    clarity: float = Form(0.85),
    master_reference_file: Optional[UploadFile] = File(None),
    has_music: bool = Form(True),
    apply_autotune: bool = Form(True),
    autotune_strength: Optional[float] = Form(None),
    style_strength: float = Form(1.0),
    split_backing: bool = Form(True),
    dereverb: bool = Form(True),
    pitch_mode: str = Form("auto"),
    key: str = Form("auto"),
    retune_ms: float = Form(40.0),
    steadiness: float = Form(0.5),
    vibrato: float = Form(0.0),
    harmony: str = Form("none"),
    guide_file: Optional[UploadFile] = File(None),
    guide_url: Optional[str] = Form(None),
    align_timing: bool = Form(True),
    ace_strength: float = Form(0.7),
    ace_lyrics: Optional[str] = Form(None),
):
    _require_user(request)
    url = spotify_url or youtube_url
    if not audio_file and not url:
        raise HTTPException(status_code=400, detail="Please provide an audio file, YouTube URL, or Spotify URL.")
    if mode not in ("convert", "my_voice"):
        raise HTTPException(status_code=400, detail="mode must be 'convert' or 'my_voice'")
    if model_name == "raw" and mode != "my_voice":
        raise HTTPException(status_code=400, detail="'Keep my voice (raw)' is only available in My Voice mode.")

    if engine in ("ace", "ace_ai") and not (ace_lyrics or "").strip():
        raise HTTPException(status_code=400, detail="Paste the song's lyrics for the ACE engine (they are required).")
    if engine == "ace":
        v = ace_voice.voice_for_model(model_name)
        if not v:
            raise HTTPException(status_code=400, detail="The ACE engine is available for Arijit Singh only.")
        if not ace_voice.lora_path(v):
            raise HTTPException(status_code=400, detail="Train the Arijit ACE voice first (Engine: ACE, then Train voice).")

    source_type = "file" if audio_file else _url_source(url)
    job_id = job_manager.create_job(metadata={
        "source_type": source_type,
        "youtube_url": youtube_url,
        "spotify_url": spotify_url,
        "filename": audio_file.filename if audio_file else None,
        "model_name": model_name,
        "mode": mode,
        "pitch_shift": pitch_shift,
        "f0_method": f0_method
    })

    params = studio_pipeline.JobParams(
        mode=mode,
        source_type=source_type,
        file_path=_save_upload(audio_file, job_id) if audio_file else None,
        url=None if audio_file else url,
        model_name=model_name,
        engine=engine if engine in ("auto", "rvc", "seedvc", "ace", "ace_ai") else "auto",
        ace_strength=max(0.1, min(1.0, ace_strength)),
        ace_lyrics=(ace_lyrics or "")[:4096],
        pitch_shift=pitch_shift,
        f0_method=f0_method,
        index_rate=index_rate,
        protect=protect,
        style_strength=style_strength,
        has_music=has_music,
        split_backing=split_backing,
        dereverb=dereverb,
        pitch_mode=pitch_mode if apply_autotune else "off",
        key=key,
        correction_strength=autotune_strength,
        retune_ms=retune_ms,
        steadiness=steadiness,
        vibrato=vibrato,
        harmony=harmony,
        autotune=model_name != "raw",
        guide_source_type="file" if guide_file else _url_source(guide_url),
        guide_file_path=_save_upload(guide_file, f"{job_id}_guide") if guide_file else None,
        guide_url=None if guide_file else guide_url,
        align_timing=align_timing,
        vocal_gain_db=vocal_gain_db,
        inst_gain_db=inst_gain_db,
        reverb_amount=reverb_amount,
        echo_amount=echo_amount,
        warmth=warmth,
        clarity=clarity,
        master_reference=_save_upload(master_reference_file, f"{job_id}_master_ref") if master_reference_file else None,
    )
    JOB_EXECUTOR.submit(run_pipeline, job_id, params)
    return JSONResponse(content={"job_id": job_id, "status": "queued", "message": "Job queued successfully"})


@app.post("/api/jobs/{job_id}/rerender")
async def rerender_section(
    job_id: str,
    start_sec: float = Form(...),
    end_sec: float = Form(...),
    pitch_shift: Optional[int] = Form(None),
    correction_strength: Optional[float] = Form(None),
    index_rate: Optional[float] = Form(None),
    protect: Optional[float] = Form(None),
    style_strength: Optional[float] = Form(None),
):
    """Re-sing only one section of a finished job with new settings."""
    job = job_manager.get_job(job_id)
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    if not job or job.get("status") != "completed" or not os.path.exists(os.path.join(job_dir, "pipeline_state.json")):
        raise HTTPException(status_code=400, detail="Job must be a completed job from this version of Lyra.")
    overrides = {"pitch_shift": pitch_shift, "correction_strength": correction_strength,
                 "index_rate": index_rate, "protect": protect, "style_strength": style_strength}

    def _work():
        try:
            job_manager.update_job(job_id, message=f"Re-rendering {start_sec:.1f}s-{end_sec:.1f}s...")
            studio_pipeline.rerender_section(job_dir, start_sec, end_sec, overrides,
                                             lambda p, m: job_manager.update_job(job_id, message=m))
            job_manager.update_job(job_id, message=f"Section {start_sec:.1f}s-{end_sec:.1f}s re-rendered.")
        except Exception as e:
            job_manager.update_job(job_id, message=f"Section re-render failed: {e}")

    future = JOB_EXECUTOR.submit(_work)
    await asyncio.wrap_future(future)
    now_ts = int(time.time() * 1000)
    return JSONResponse(content={
        "status": "success",
        "master_mp3": f"/api/audio/{job_id}/master_mp3?t={now_ts}",
        "master_clean_mp3": f"/api/audio/{job_id}/master_clean_mp3?t={now_ts}",
        "vocal_wav": f"/api/audio/{job_id}/vocal_converted?t={now_ts}",
    })


# personal voices
@app.get("/api/voices")
async def list_voices():
    return JSONResponse(content={"voices": voices.list_custom_voices()})


@app.post("/api/voices/upload")
async def upload_voice(name: str = Form(...), model_file: UploadFile = File(...), index_file: Optional[UploadFile] = File(None)):
    """Register an RVC v2 .pth (+ optional .index) trained elsewhere as a personal voice."""
    if not (model_file.filename or "").endswith(".pth"):
        raise HTTPException(status_code=400, detail="Model must be an RVC .pth file")
    stamp = str(int(time.time() * 1000))
    pth = _save_upload(model_file, f"voice_{stamp}")
    idx = _save_upload(index_file, f"voice_{stamp}") if index_file else None
    meta = voices.register_uploaded_voice(name, pth, idx)
    return JSONResponse(content={"voice": meta})


@app.post("/api/voices/train")
async def train_voice(
    name: str = Form(...),
    recordings: list[UploadFile] = File(...),
    preset: str = Form("standard"),
    steps: Optional[int] = Form(None),
):
    """Train a personal voice model from 10-20 minutes of your own recordings."""
    meta = voices.new_voice(name, status="queued")
    vid = meta["id"]
    data_dir = os.path.join(voices.CUSTOM_ROOT, vid, "recordings")
    os.makedirs(data_dir, exist_ok=True)
    paths = []
    import subprocess
    for i, rec in enumerate(recordings):
        raw = os.path.join(data_dir, f"{i:03d}_{os.path.basename(rec.filename or 'take')}")
        with open(raw, "wb") as f:
            shutil.copyfileobj(rec.file, f)
        # Browser recordings arrive as webm/ogg; normalise everything to WAV
        dest = os.path.splitext(raw)[0] + ".wav"
        try:
            subprocess.run(["ffmpeg", "-y", "-i", raw, "-ar", "44100", "-ac", "1", dest], capture_output=True, check=True)
            if dest != raw:
                os.remove(raw)
            paths.append(dest)
        except Exception:
            paths.append(raw)
    if preset not in ("auto", "quick", "standard", "best"):
        preset = "auto"
    if steps is not None:
        steps = int(max(100, min(steps, 20000)))

    def _work():
        import voice_training
        try:
            audio_processor.unload_vc_cache()
            voice_training.train_personal_voice(vid, paths, steps=steps, preset=preset)
        except Exception as e:
            print(f"Voice training failed for {vid}: {e}")

    JOB_EXECUTOR.submit(_work)
    return JSONResponse(content={"voice": meta})


@app.get("/api/voices/{voice_id}")
async def get_voice(voice_id: str):
    meta = voices.read_meta(voice_id)
    if not meta:
        raise HTTPException(status_code=404, detail="Voice not found")
    return JSONResponse(content={"voice": meta})


@app.delete("/api/voices/{voice_id}")
async def delete_voice(voice_id: str):
    audio_processor.unload_vc_cache()
    if not voices.delete_voice(voice_id):
        raise HTTPException(status_code=404, detail="Voice not found")
    return JSONResponse(content={"status": "deleted", "id": voice_id})


@app.post("/api/models/{model_id}/reference")
async def upload_reference(model_id: str, sample: UploadFile = File(...)):
    """A dry, solo clip of a voice (10-30s) that lets Seed-VC sing as it."""
    info = audio_processor.resolve_model_info(model_id)
    if info["id"] != model_id:
        raise HTTPException(status_code=404, detail="Unknown voice")
    src = _save_upload(sample, f"ref_{int(time.time() * 1000)}")
    try:
        path = engines.save_reference_upload(src, info)
    finally:
        try:
            os.remove(src)
        except Exception:
            pass
    if not path:
        raise HTTPException(status_code=400, detail="No clear singing found in that clip")
    return JSONResponse(content={"status": "ok", "engines": engines.engine_options(info)})


@app.get("/api/storage")
async def storage_status():
    return JSONResponse(content=resources.storage_report(OUTPUTS_DIR))


@app.post("/api/storage/cleanup")
async def storage_cleanup():
    """Remove temporary files from every finished song (results are kept)."""
    freed = 0.0
    for jid in os.listdir(OUTPUTS_DIR):
        jdir = os.path.join(OUTPUTS_DIR, jid)
        job = job_manager.get_job(jid)
        if os.path.isdir(jdir) and (not job or job.get("status") in ("completed", "error")):
            freed += resources.cleanup_job(jdir)
    for name in os.listdir(UPLOADS_DIR):
        p = os.path.join(UPLOADS_DIR, name)
        if os.path.isfile(p) and time.time() - os.path.getmtime(p) > 3600:
            freed += os.path.getsize(p) / 1e6
            os.remove(p)
    return JSONResponse(content={"freed_mb": round(freed), **resources.storage_report(OUTPUTS_DIR)})


@app.get("/api/engines")
async def engine_status():
    """Which voice engines are installed and which one each voice will use."""
    per_voice = {}
    ids = list(audio_processor.AVAILABLE_MODELS) + [v["id"] for v in voices.list_custom_voices()]
    for vid in ids:
        info = audio_processor.resolve_model_info(vid)
        engine, reason = engines.choose_engine(info, "auto")
        per_voice[vid] = {"available": engines.engine_options(info), "auto": engine, "reason": reason,
                          "label": engines.ENGINE_LABELS.get(engine, engine)}
    return JSONResponse(content={
        "seedvc_installed": engines.seedvc_available(),
        "labels": engines.ENGINE_LABELS,
        "voices": per_voice,
        "benchmark": engines.read_engine_choices(),
    })


# composer exports
@app.get("/api/stems/{job_id}/all.zip")
async def download_all_stems(job_id: str):
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="No files found for this job")
    zip_base = os.path.join(job_dir, "lyra_stems")
    staging = os.path.join(job_dir, "_zip")
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging, exist_ok=True)

    # Collect available stems directly from job_dir
    stems_to_zip = {
        "master_cover.mp3": "master_remastered.mp3",
        "lead_vocals.wav": "converted_vocals.wav",
        "instrumental.wav": "accompaniment.wav"
    }
    for dest_name, src_name in stems_to_zip.items():
        src_path = os.path.join(job_dir, src_name)
        if os.path.exists(src_path):
            shutil.copy(src_path, os.path.join(staging, dest_name))

    stems_dir = os.path.join(job_dir, "stems")
    if os.path.isdir(stems_dir):
        for f in os.listdir(stems_dir):
            sp = os.path.join(stems_dir, f)
            if os.path.isfile(sp):
                shutil.copy(sp, os.path.join(staging, f))

    extra = [os.path.join(job_dir, f) for f in ("melody.mid", "analysis.json", "meta.json")]
    for f in extra:
        if os.path.exists(f):
            shutil.copy(f, staging)

    path = shutil.make_archive(zip_base, "zip", staging)
    shutil.rmtree(staging, ignore_errors=True)
    return FileResponse(path, media_type="application/zip", filename=f"Lyra_{job_id}_stems.zip")


@app.get("/api/stems/{job_id}/{stem}")
async def get_stem(job_id: str, stem: str, request: Request, download: bool = False):
    if not stem.replace("_", "").isalnum():
        raise HTTPException(status_code=400, detail="Invalid stem name")
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    path = os.path.join(job_dir, "stems", f"{stem}.wav")
    if not os.path.exists(path):
        # Fallback to stems stored directly in job_dir
        alt_map = {
            "lead_vocal_converted": "converted_vocals.wav",
            "vocals": "converted_vocals.wav",
            "accompaniment": "accompaniment.wav",
            "instrumental": "accompaniment.wav"
        }
        alt = alt_map.get(stem)
        if alt and os.path.exists(os.path.join(job_dir, alt)):
            path = os.path.join(job_dir, alt)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Stem not found")
    return stream_audio_file(path, request, "audio/wav", download=download, download_filename=f"Lyra_{stem}.wav")


@app.get("/api/midi/{job_id}")
async def get_midi(job_id: str):
    path = os.path.join(OUTPUTS_DIR, job_id, "melody.mid")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="No MIDI for this job")
    return FileResponse(path, media_type="audio/midi", filename=f"Lyra_{job_id}_melody.mid")


@app.get("/api/melody/{job_id}")
async def get_melody_notes(job_id: str):
    """Notes of the final melody (for the piano-roll view)."""
    path = os.path.join(OUTPUTS_DIR, job_id, "melody.mid")
    analysis_path = os.path.join(OUTPUTS_DIR, job_id, "analysis.json")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="No melody for this job")
    notes = _read_midi_notes(path)
    analysis = {}
    if os.path.exists(analysis_path):
        with open(analysis_path) as f:
            analysis = json.load(f)
    return JSONResponse(content={"notes": notes, "analysis": analysis})


def _read_midi_notes(path: str) -> list:
    """Minimal reader for the type-0 files melody.py writes."""
    import struct
    with open(path, "rb") as f:
        data = f.read()
    ppq = struct.unpack(">H", data[12:14])[0]
    pos = 22
    tick, tempo = 0, 500000
    active, notes = {}, []
    while pos < len(data):
        delta = 0
        while True:
            b = data[pos]; pos += 1
            delta = (delta << 7) | (b & 0x7F)
            if not b & 0x80:
                break
        tick += delta
        status = data[pos]
        if status == 0xFF:
            mtype, length = data[pos + 1], data[pos + 2]
            if mtype == 0x51:
                tempo = int.from_bytes(data[pos + 3: pos + 6], "big")
            pos += 3 + length
            if mtype == 0x2F:
                break
            continue
        note, vel = data[pos + 1], data[pos + 2]
        pos += 3
        sec = tick * tempo / 1e6 / ppq
        if status & 0xF0 == 0x90 and vel > 0:
            active[note] = (sec, vel)
        elif note in active:
            s, v = active.pop(note)
            notes.append({"start": round(s, 3), "end": round(sec, 3), "note": note, "velocity": v})
    return notes


@app.get("/api/spotify/info")
async def get_spotify_track_info(url: str = Query(...)):
    try:
        info = audio_processor.resolve_spotify_track_info(url)
        return JSONResponse(content={"status": "success", "data": info})
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to fetch Spotify track info: {str(e)}")


@app.post("/api/tune_preview")
async def tune_preview(audio_file: UploadFile = File(...)):
    """
    Quick "how would I sound in tune?" preview of a recorded take: note-level
    pitch correction on the F0 curve, re-synthesized in the singer's own voice.
    """
    tmp_id = f"preview_{int(time.time() * 1000)}"
    tmp_dir = os.path.join(UPLOADS_DIR, tmp_id)
    os.makedirs(tmp_dir, exist_ok=True)
    raw_path = os.path.join(tmp_dir, "raw.wav")
    standard_path = os.path.join(tmp_dir, "standard.wav")
    tuned_path = os.path.join(tmp_dir, "tuned.wav")

    try:
        with open(raw_path, "wb") as buffer:
            shutil.copyfileobj(audio_file.file, buffer)

        await asyncio.to_thread(subprocess.run, [
            "ffmpeg", "-y", "-i", raw_path,
            "-ar", "44100", "-ac", "2",
            standard_path
        ], capture_output=True, check=True)

        # Same engine as the full pipeline: correct the pitch curve, re-synthesize once.
        # Runs in a worker thread: done on the event loop it froze the whole server for
        # minutes, so other requests (like starting the conversion) timed out at the tunnel.
        import melody
        import voice_enhance
        await asyncio.to_thread(
            voice_enhance.retune_world, standard_path, tuned_path,
            lambda f0, fps: melody.correct_pitch(f0, fps=fps, strength=0.9, retune_ms=30.0, steadiness=0.6, vibrato=0.3),
        )

        with open(tuned_path, "rb") as f:
            content = f.read()

        return Response(
            content=content,
            media_type="audio/wav",
            headers={
                "Content-Disposition": "inline; filename=vocal_recording_tuned.wav"
            }
        )
    except Exception as err:
        raise HTTPException(status_code=500, detail=f"Vocal note correction failed: {err}")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.get("/api/status/{job_id}")
async def get_job_status(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JSONResponse(content=job)


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_specific_job(job_id: str):
    """Cancels a running or queued job, immediately interrupts worker thread, and removes output files."""
    with CANCELLED_JOBS_LOCK:
        CANCELLED_JOB_IDS.add(job_id)
    job_manager.delete_job(job_id)
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    if os.path.exists(job_dir):
        shutil.rmtree(job_dir, ignore_errors=True)
    return JSONResponse(content={"status": "cancelled", "job_id": job_id})


@app.post("/api/jobs/clear_queue")
async def clear_queue():
    with job_manager._lock:
        pending_ids = [jid for jid, j in job_manager._jobs.items() if j.get("status") in ["queued", "processing", "error"]]
        with CANCELLED_JOBS_LOCK:
            for jid in pending_ids:
                CANCELLED_JOB_IDS.add(jid)
        for jid in pending_ids:
            del job_manager._jobs[jid]
            job_dir = os.path.join(OUTPUTS_DIR, jid)
            if os.path.exists(job_dir):
                shutil.rmtree(job_dir, ignore_errors=True)
        job_manager._save()
    return JSONResponse(content={"status": "success", "cleared_count": len(pending_ids)})


@app.get("/api/jobs")
async def list_recent_jobs(request: Request):
    if not auth.is_auth_enabled():
        return JSONResponse(content={"jobs": job_manager.list_jobs(200, completed_only=True, cloud_only=False)})
    user_id = auth.current_user_id(request)
    if not user_id:
        return JSONResponse(content={"jobs": []})
    # Every song the account saved to R2, straight from D1 (not limited to this machine's history)
    songs = await asyncio.to_thread(d1_db.list_songs, user_id)
    jobs = []
    for song in songs:
        local = job_manager.get_job(song["id"])
        if local and local.get("status") == "completed" and (local.get("results") or {}).get("saved_to_cloud"):
            jobs.append(local)
        else:
            job_manager.remember_job(song)
            jobs.append(song)
    return JSONResponse(content={"jobs": jobs})


@app.post("/api/jobs/{job_id}/save_to_cloud")
async def save_job_to_cloud(job_id: str, request: Request):
    """
    Saves ONLY 1 single audio file (Master 3D) to Cloudflare R2 upon explicit user confirmation.
    Other stems/clean versions are not uploaded to save storage.
    Frees up heavy local scratch WAV files.
    """
    user_id = _require_user(request)
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    if not os.path.exists(job_dir):
        for alt in [
            os.path.join(BASE_DIR, "outputs", job_id),
            os.path.join("/content/drive/MyDrive/lyra-songs", job_id),
            os.path.join("/content/drive/MyDrive/ysra-songs", job_id)
        ]:
            if os.path.exists(alt):
                job_dir = alt
                break

    if not os.path.exists(job_dir):
        raise HTTPException(status_code=404, detail="Job directory not found")

    job = job_manager.get_job(job_id)
    if not job:
        meta_p = os.path.join(job_dir, "meta.json")
        if os.path.exists(meta_p):
            try:
                with open(meta_p) as f:
                    job = json.load(f)
                    job_manager._jobs[job_id] = job
            except Exception:
                pass
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

    # Locate the Master 3D audio file
    master_file = None
    for candidate in ["master_remastered.mp3", "master_3d.mp3", "master_remastered.opus", "master_remastered.wav", "master_clean.mp3", "master_clean.wav"]:
        cand_path = os.path.join(job_dir, candidate)
        if os.path.exists(cand_path) and os.path.getsize(cand_path) > 1000:
            master_file = cand_path
            break

    if not master_file:
        raise HTTPException(status_code=404, detail="Master 3D audio file not found to save")

    if not r2_storage.is_r2_configured():
        raise HTTPException(status_code=500, detail="Cloudflare R2 cloud storage is not configured")

    # Upload ONLY the 1 Master 3D version to R2
    remote_key = f"{job_id}/master_3d.mp3"
    content_type = "audio/mpeg" if master_file.endswith(".mp3") else ("audio/wav" if master_file.endswith(".wav") else "audio/ogg; codecs=opus")
    cloud_url = r2_storage.upload_audio_to_r2(master_file, remote_key, content_type=content_type)
    if not cloud_url:
        raise HTTPException(status_code=500, detail="Failed to upload Master 3D to Cloudflare R2")

    if user_id:
        title = (job.get("results") or {}).get("title") or (job.get("metadata") or {}).get("title") or job_id
        try:
            song_record = {
                "id": job_id,
                "status": "completed",
                "progress": 100,
                "created_at": job.get("created_at", time.time()),
                "metadata": job.get("metadata", {}),
                "results": job.get("results", {}),
            }
            await asyncio.to_thread(d1_db.add_song, job_id, user_id, title, cloud_url, song_record)
        except Exception as e:
            raise HTTPException(status_code=502, detail=f"Saved to R2 but could not record the song in D1: {e}")

    # Update job metadata in memory and disk
    if "results" not in job:
        job["results"] = {}
    job["results"]["saved_to_cloud"] = True
    job["results"]["cloud_master_3d_url"] = cloud_url
    job["saved_to_cloud"] = True

    try:
        drive_folder = export_song_to_drive(job_id, job_dir, job["results"])
        if drive_folder:
            job["results"]["drive_folder"] = drive_folder
    except Exception as e:
        print("Could not update Drive folder on save_to_cloud:", e)

    job_manager._jobs[job_id] = job
    job_manager._save()

    meta_path = os.path.join(job_dir, "meta.json")
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r") as f:
                data = json.load(f)
            if "results" not in data:
                data["results"] = {}
            data["results"]["saved_to_cloud"] = True
            data["results"]["cloud_master_3d_url"] = cloud_url
            with open(meta_path, "w") as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print("Error updating meta.json:", e)

    # Update central R2 cloud catalog so all environments (Colab, Mac, Web) stay in sync
    try:
        catalog = r2_storage.get_cloud_catalog()
        catalog[job_id] = {
            "id": job_id,
            "status": "completed",
            "progress": 100,
            "created_at": job.get("created_at", time.time()),
            "updated_at": time.time(),
            "metadata": job.get("metadata", {}),
            "results": job.get("results", {})
        }
        r2_storage.save_cloud_catalog(catalog)
        job_manager.sync_cloud_catalog()
    except Exception as e:
        print("Error saving cloud catalog to R2:", e)

    # Clean up only temporary intermediate scratch files; keep finished stems & previews
    _SAVE_KEEP = {
        "meta.json", "pipeline_state.json",
        "master_remastered.mp3", "master_remastered.wav",
        "master_clean.mp3", "master_clean.wav",
        "converted_vocals.wav", "vocal_processed.wav", "vocal_processed.mp3",
        "accompaniment.wav", "accompaniment.mp3", "instrumental.wav",
        "vocals.wav", "vocals.mp3", "input_audio.wav"
    }
    if not job_dir.startswith("/content/drive"):
        for fname in os.listdir(job_dir):
            if fname not in _SAVE_KEEP:
                try:
                    fpath = os.path.join(job_dir, fname)
                    if os.path.isfile(fpath):
                        os.remove(fpath)
                    elif os.path.isdir(fpath):
                        shutil.rmtree(fpath, ignore_errors=True)
                except Exception:
                    pass

    return JSONResponse(content={
        "status": "success",
        "message": "Master 3D saved to Cloudflare R2 cloud storage successfully!",
        "cloud_url": cloud_url,
        "saved_to_cloud": True
    })


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str, request: Request):
    if auth.is_auth_enabled():
        owner = await asyncio.to_thread(d1_db.get_song_owner, job_id)
        if owner:
            if owner != auth.current_user_id(request):
                raise HTTPException(status_code=403, detail="This song belongs to another account")
            await asyncio.to_thread(d1_db.delete_song, job_id)
    success = job_manager.delete_job(job_id)
    # Remove files if exist
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    if os.path.exists(job_dir):
        shutil.rmtree(job_dir, ignore_errors=True)
    # Remove from cloud catalog if present
    try:
        catalog = r2_storage.get_cloud_catalog()
        if job_id in catalog:
            del catalog[job_id]
            r2_storage.save_cloud_catalog(catalog)
    except Exception:
        pass
    if not success:
        raise HTTPException(status_code=404, detail="Job not found")
    return JSONResponse(content={"status": "deleted", "job_id": job_id})


def _find_job_dir(job_id: str, job: Optional[dict]) -> str:
    """Local folder of a finished job (falls back to its Drive copy)."""
    drive_folder = (job.get("results") or {}).get("drive_folder") if job else None
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    if not os.path.isdir(job_dir):
        for cand_dir in [
            drive_folder,
            os.path.join(OUTPUTS_DIR, ".internal_jobs", job_id),
            os.path.join(BASE_DIR, "outputs", job_id),
            os.path.join("/content/drive/MyDrive/lyra-songs", job_id),
            os.path.join("/content/drive/MyDrive/lyra-songs", ".internal_jobs", job_id),
            os.path.join("/content/drive/MyDrive/ysra-songs", job_id)
        ]:
            if cand_dir and os.path.isdir(cand_dir):
                job_dir = cand_dir
                break
    return job_dir


@app.post("/api/autotune")
async def toggle_autotune(
    job_id: str = Form(...),
    enabled: bool = Form(True),
    vocal_gain_db: float = Form(0.0),
    inst_gain_db: float = Form(0.0),
    reverb_amount: float = Form(0.0),
    echo_amount: float = Form(0.0),
):
    """Switch soulful autotune on the finished lead vocal, then re-mix with the current rack settings."""
    job = job_manager.get_job(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(status_code=400, detail="Job must be completed before applying autotune.")
    job_dir = _find_job_dir(job_id, job)
    if not os.path.exists(os.path.join(job_dir, "converted_vocals.wav")):
        raise HTTPException(status_code=404, detail="The converted vocal for this song is not on the server, so autotune can't be applied.")

    # Clear lingering VC caches & GPU buffers to give maximum headroom for autotune vocoding
    try:
        audio_processor.unload_vc_cache()
        audio_processor.clear_memory()
    except Exception:
        pass

    try:
        await asyncio.to_thread(studio_pipeline.set_autotune, job_dir, enabled)
    except Exception as e:
        logger.error(f"Autotune toggle failed for {job_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Autotune failed: {e}")

    # The Clean master is only rebuilt when missing, so drop it to pick up the new vocal
    for name in ("master_clean.wav", "master_clean.mp3"):
        try:
            os.remove(os.path.join(job_dir, name))
        except FileNotFoundError:
            pass
    resp = await quick_remix(job_id=job_id, vocal_gain_db=vocal_gain_db, inst_gain_db=inst_gain_db,
                             reverb_amount=reverb_amount, echo_amount=echo_amount, warmth=0.55, clarity=0.85,
                             center_anchor=1.0, presence_boost_db=2.8, apply_autotune=False, autotune_strength=0.0,
                             master_reference_file=None, clear_master_reference=False)

    # The player's Solo vocal streams the MP3 preview, which a quick remix does not rebuild
    proc_wav = os.path.join(job_dir, "vocal_processed.wav")
    if os.path.exists(proc_wav):
        await asyncio.to_thread(subprocess.run, ["ffmpeg", "-y", "-i", proc_wav, "-codec:a", "libmp3lame", "-q:a", "4",
                                                 os.path.join(job_dir, "vocal_processed.mp3")], capture_output=True)

    results = job.get("results") or {}
    results["autotune"] = enabled
    job_manager.update_job(job_id, results=results)
    return resp


@app.post("/api/remix")
async def quick_remix(
    job_id: str = Form(...),
    vocal_gain_db: float = Form(2.8),
    inst_gain_db: float = Form(-7.5),
    reverb_amount: float = Form(0.05),
    echo_amount: float = Form(0.03),
    warmth: float = Form(0.55),
    clarity: float = Form(0.85),
    center_anchor: float = Form(1.0),
    presence_boost_db: float = Form(2.8),
    apply_autotune: bool = Form(True),
    autotune_strength: float = Form(0.50),
    master_reference_file: Optional[UploadFile] = File(None),
    clear_master_reference: bool = Form(False),
):
    """
    Rapidly re-masters and re-mixes existing converted stems with autotune, spiral echo, and reverb without re-running neural RVC.
    """
    job = job_manager.get_job(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(status_code=400, detail="Job must be completed before remixing.")

    drive_folder = (job.get("results") or {}).get("drive_folder") if job else None
    job_dir = _find_job_dir(job_id, job)

    # Locate the vocal stem across all candidate names and locations
    vocal_candidates = [
        "converted_vocals.wav",
        "vocal_processed.wav",
        "03 - Lead Vocal (Polished AI Stem).wav",
        "vocals_with_harmony.wav",
        "arijit_vocals.wav",
        "vocal_autotuned.wav",
        "vocals_lead_dry.wav",
        "vocals.wav",
        "input_audio.wav"
    ]
    vocal_path = None
    for d in [job_dir, drive_folder]:
        if d and os.path.isdir(d):
            for candidate in vocal_candidates:
                p = os.path.join(d, candidate)
                if os.path.exists(p) and os.path.getsize(p) > 100:
                    vocal_path = p
                    break
            if vocal_path:
                break

    # Locate the instrumental backing track
    inst_candidates = [
        "accompaniment.wav",
        "04 - Backing Track (Instrumental Stem).wav",
        os.path.join("guide", "accompaniment.wav"),
        "instrumental.wav"
    ]
    inst_path = None
    for d in [job_dir, drive_folder]:
        if d and os.path.isdir(d):
            for candidate in inst_candidates:
                p = os.path.join(d, candidate)
                if os.path.exists(p) and os.path.getsize(p) > 100:
                    inst_path = p
                    break
            if inst_path:
                break

    raw_vocal_path = None
    for cand in ["vocals_lead_dry.wav", "05 - Original Input Vocal.wav", "vocals.wav", "input_audio.wav"]:
        for d in [job_dir, drive_folder]:
            if d and os.path.isdir(d):
                p = os.path.join(d, cand)
                if os.path.exists(p) and os.path.getsize(p) > 100:
                    raw_vocal_path = p
                    break
        if raw_vocal_path:
            break

    if not vocal_path:
        raise HTTPException(status_code=404, detail="Vocal stem missing")

    # Optional: master to match a finished reference song (kept for later remixes)
    # (quick_remix is also called directly from Python, so only real values count here)
    saved_ref = os.path.join(job_dir, audio_processor.MASTER_REFERENCE_NAME)
    if clear_master_reference is True and os.path.exists(saved_ref):
        os.remove(saved_ref)
    if isinstance(master_reference_file, StarletteUploadFile):
        uploaded = _save_upload(master_reference_file, f"{job_id}_master_ref")
        await asyncio.to_thread(studio_pipeline.save_master_reference, uploaded, job_dir)
        try:
            os.remove(uploaded)
        except Exception:
            pass

    # Re-run master with the new acoustics & balance (in a worker thread so the server stays responsive)
    await asyncio.to_thread(
        audio_processor.master_and_remaster_track,
        vocal_wav=vocal_path,
        inst_wav=inst_path if (inst_path and os.path.exists(inst_path)) else None,
        output_dir=job_dir,
        raw_vocal_wav=raw_vocal_path if (raw_vocal_path and os.path.exists(raw_vocal_path)) else None,
        vocal_gain_db=vocal_gain_db,
        inst_gain_db=inst_gain_db,
        reverb_amount=reverb_amount,
        echo_amount=echo_amount,
        warmth=warmth,
        clarity=clarity,
        apply_autotune=False,
        center_anchor=center_anchor,
        presence_boost_db=presence_boost_db,
        is_quick_remix=True
    )

    # Sync updated master stems to Google Drive if configured
    if drive_folder and os.path.isdir(drive_folder):
        try:
            for s_name, d_name in [
                ("master_remastered.mp3", "01 - Master 3D (Spatial Remaster).mp3"),
                ("master_remastered.wav", "01 - Master 3D (Lossless 24-bit).wav"),
                ("vocal_processed.wav", "03 - Lead Vocal (Polished AI Stem).wav")
            ]:
                s_p = os.path.join(job_dir, s_name)
                d_p = os.path.join(drive_folder, d_name)
                if os.path.exists(s_p) and os.path.abspath(s_p) != os.path.abspath(d_p):
                    shutil.copy2(s_p, d_p)
        except Exception as e:
            logger.warning(f"Could not sync remixed stems to Google Drive: {e}")

    now_ts = int(time.time() * 1000)
    return JSONResponse(content={
        "status": "success",
        "message": "Remastered track updated successfully with new balance, autotune, echo, and reverb parameters!",
        "master_wav": f"/api/audio/{job_id}/master_wav?t={now_ts}",
        "master_mp3": f"/api/audio/{job_id}/master_mp3?t={now_ts}",
        "master_clean_wav": f"/api/audio/{job_id}/master_clean_wav?t={now_ts}",
        "master_clean_mp3": f"/api/audio/{job_id}/master_clean_mp3?t={now_ts}",
        "vocal_wav": f"/api/audio/{job_id}/vocal_arijit?t={now_ts}"
    })


def stream_audio_file(file_path: str, request: Request, media_type: str, download: bool = False, download_filename: str = ""):
    file_size = os.path.getsize(file_path)
    range_header = request.headers.get("range")

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Type": media_type,
        "Cache-Control": "no-cache, no-store, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0",
    }
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{download_filename or os.path.basename(file_path)}"'

    # Handle HEAD request for browser audio preflight
    if request.method == "HEAD":
        headers["Content-Length"] = str(file_size)
        return Response(status_code=200, headers=headers)

    # Handle byte range seeking (e.g. user drags timeline slider)
    if range_header and range_header.startswith("bytes="):
        try:
            range_spec = range_header.replace("bytes=", "").strip()
            parts = range_spec.split("-")
            start = int(parts[0]) if parts[0] else 0
            end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
            end = min(end, file_size - 1)

            if start > end or start >= file_size:
                return Response(status_code=416, headers={"Content-Range": f"bytes */{file_size}"})

            length = end - start + 1

            def iter_chunk():
                with open(file_path, "rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk_size = min(remaining, 64 * 1024)
                        data = f.read(chunk_size)
                        if not data:
                            break
                        remaining -= len(data)
                        yield data

            headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            headers["Content-Length"] = str(length)
            return StreamingResponse(iter_chunk(), status_code=206, headers=headers, media_type=media_type)
        except Exception:
            pass

    # Standard streaming response
    def iter_full():
        with open(file_path, "rb") as f:
            while chunk := f.read(64 * 1024):
                yield chunk

    headers["Content-Length"] = str(file_size)
    return StreamingResponse(iter_full(), status_code=200, headers=headers, media_type=media_type)


@app.api_route("/api/audio/{job_id}/{track_type}", methods=["GET", "HEAD"])
async def get_audio_file(job_id: str, track_type: str, request: Request, download: bool = False):
    job_dir = os.path.join(OUTPUTS_DIR, job_id)
    job_obj = job_manager.get_job(job_id)
    drive_folder = (job_obj.get("results") or {}).get("drive_folder") if job_obj else None
    if not os.path.isdir(job_dir):
        for cand_dir in [
            drive_folder,
            os.path.join(OUTPUTS_DIR, ".internal_jobs", job_id),
            os.path.join(BASE_DIR, "outputs", job_id),
            os.path.join("/content/drive/MyDrive/lyra-songs", job_id),
            os.path.join("/content/drive/MyDrive/lyra-songs", ".internal_jobs", job_id),
            os.path.join("/content/drive/MyDrive/ysra-songs", job_id)
        ]:
            if cand_dir and os.path.isdir(cand_dir):
                job_dir = cand_dir
                break
    
    # Check for processed vocal stem with studio acoustics first
    vocal_filename = "vocal_processed.wav"
    for cand in ["vocal_processed.wav", "converted_vocals.wav", "arijit_vocals.wav"]:
        if os.path.exists(os.path.join(job_dir, cand)):
            vocal_filename = cand
            break
    
    file_map = {
        "input": "input_audio.wav",
        "vocal_original": "vocals.mp3" if (not download and os.path.exists(os.path.join(job_dir, "vocals.mp3"))) else "vocals.wav",
        "instrumental": "accompaniment.mp3" if (not download and os.path.exists(os.path.join(job_dir, "accompaniment.mp3"))) else (
            "accompaniment.wav" if os.path.exists(os.path.join(job_dir, "accompaniment.wav")) else (
                "guide/accompaniment.wav" if os.path.exists(os.path.join(job_dir, "guide", "accompaniment.wav")) else "instrumental.wav")),
        "vocal_arijit": (vocal_filename[:-4] + ".mp3") if (not download and os.path.exists(os.path.join(job_dir, vocal_filename[:-4] + ".mp3"))) else vocal_filename,
        "vocal_converted": (vocal_filename[:-4] + ".mp3") if (not download and os.path.exists(os.path.join(job_dir, vocal_filename[:-4] + ".mp3"))) else vocal_filename,
        "vocal_autotuned": "vocal_autotuned.wav",
        "master_wav": "master_remastered.wav",
        "master_mp3": "master_remastered.mp3",
        "master_clean_wav": "master_clean.wav",
        "master_clean_mp3": "master_clean.mp3",
        "master_clean": "master_clean.mp3",
    }
    
    filename = file_map.get(track_type)
    if not filename:
        raise HTTPException(status_code=400, detail="Invalid track type")
        
    file_path = os.path.join(job_dir, filename)
    if not os.path.exists(file_path):
        # Check stem aliases in job_dir or drive_folder
        stem_aliases = {
            "master_mp3": ["01 - Master 3D (Spatial Remaster).mp3", "master_remastered.mp3", "master_3d.mp3"],
            "master_wav": ["01 - Master 3D (Lossless 24-bit).wav", "master_remastered.wav"],
            "master_clean_mp3": ["02 - Master Natural Clean.mp3", "master_clean.mp3"],
            "master_clean_wav": ["02 - Master Natural Clean.wav", "master_clean.wav"],
            "vocal_converted": ["03 - Lead Vocal (Polished AI Stem).wav", "03 - Lead Vocal (Polished AI Stem).mp3", "vocal_processed.wav"],
            "vocal_arijit": ["03 - Lead Vocal (Polished AI Stem).wav", "03 - Lead Vocal (Polished AI Stem).mp3", "vocal_processed.wav"],
            "instrumental": ["04 - Backing Track (Instrumental Stem).mp3", "04 - Backing Track (Instrumental Stem).wav", "accompaniment.mp3", "accompaniment.wav", "instrumental.wav"],
            "vocal_original": ["05 - Original Input Vocal.mp3", "05 - Original Input Vocal.wav", "vocals.mp3", "vocals.wav"]
        }
        for alt_alias in stem_aliases.get(track_type, []):
            for d in [job_dir, drive_folder]:
                if d:
                    cand_p = os.path.join(d, alt_alias)
                    if os.path.exists(cand_p) and os.path.getsize(cand_p) > 100:
                        file_path = cand_p
                        break
            if os.path.exists(file_path):
                break
    if not os.path.exists(file_path):
        # Ensure clean unremastered master is synthesized on the fly if missing (0% remastering)
        if track_type in ["master_clean", "master_clean_mp3", "master_clean_wav"]:
            clean_wav, clean_mp3 = audio_processor.export_clean_unremastered_master(job_dir)
            target_f = clean_mp3 if track_type != "master_clean_wav" else clean_wav
            if os.path.exists(target_f) and os.path.getsize(target_f) > 100:
                file_path = target_f
            else:
                for alt in ["master_clean.mp3", "master_clean.wav"]:
                    alt_p = os.path.join(job_dir, alt)
                    if os.path.exists(alt_p) and os.path.getsize(alt_p) > 100:
                        file_path = alt_p
                        break
        # Fallbacks for master tracks
        elif track_type in ["master_mp3", "master_wav"]:
            for alt in ["master_remastered.mp3", "master_remastered.wav", "vocal_processed.wav", "converted_vocals.wav", "arijit_vocals.wav", "vocal_pitch_perfect.wav", "vocals.wav"]:
                alt_p = os.path.join(job_dir, alt)
                if os.path.exists(alt_p) and os.path.getsize(alt_p) > 100:
                    file_path = alt_p
                    break
        elif track_type in ["vocal_arijit", "vocal_converted", "vocal_autotuned"]:
            for alt in ["vocal_processed.wav", "converted_vocals.wav", "vocal_autotuned.wav", "arijit_vocals.wav", "vocal_pitch_perfect.wav", "vocals.wav"]:
                alt_p = os.path.join(job_dir, alt)
                if os.path.exists(alt_p) and os.path.getsize(alt_p) > 100:
                    file_path = alt_p
                    break
        elif track_type in ["vocal_original", "input"]:
            for alt in ["vocals.wav", "input_audio.wav", "vocals_lead_dry.wav", "vocals_timing_aligned.wav"]:
                alt_p = os.path.join(job_dir, alt)
                if os.path.exists(alt_p) and os.path.getsize(alt_p) > 100:
                    file_path = alt_p
                    break

        if not os.path.exists(file_path):
            if r2_storage.is_r2_configured():
                candidate_keys = [f"{job_id}/{filename}"]
                if track_type in ["master_mp3", "master_wav", "master"]:
                    candidate_keys = [f"{job_id}/master_3d.mp3", f"{job_id}/master_remastered.mp3", f"{job_id}/{filename}"]
                for ck in candidate_keys:
                    r2_url = r2_storage.get_r2_presigned_url(ck)
                    if r2_url:
                        from fastapi.responses import RedirectResponse
                        return RedirectResponse(url=r2_url, status_code=307)
            raise HTTPException(status_code=404, detail=f"Audio file '{filename}' not found for job {job_id}")

    # For streaming browser playback, serve lightweight MP3 if available or convert fast
    if not download and file_path.endswith(".wav"):
        mp3_preview = file_path[:-4] + ".mp3"
        if os.path.exists(mp3_preview) and os.path.getsize(mp3_preview) > 100:
            file_path = mp3_preview
        elif os.path.exists(file_path):
            try:
                subprocess.run(
                    ["ffmpeg", "-y", "-i", file_path, "-codec:a", "libmp3lame", "-b:a", "192k", mp3_preview],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=8
                )
                if os.path.exists(mp3_preview) and os.path.getsize(mp3_preview) > 100:
                    file_path = mp3_preview
            except Exception:
                pass

    media_type = "audio/mpeg" if file_path.endswith(".mp3") else "audio/wav"
    download_filename = f"StudioMaster_{track_type}_{os.path.basename(file_path)}"
    return stream_audio_file(file_path, request, media_type, download=download, download_filename=download_filename)


@app.get("/api/models")
async def get_available_models():
    models_list = []
    seen = set()
    for m_id, m in audio_processor.AVAILABLE_MODELS.items():
        if m["id"] in seen:
            continue
        seen.add(m["id"])
        pth_path = os.path.join(m["dir"], m["pth"])
        idx_path = os.path.join(m["dir"], m["index"])
        models_list.append({
            "id": m["id"],
            "name": m["name"],
            "tagline": m["tagline"],
            "is_ready": os.path.exists(pth_path),
            "weights_size_mb": round(os.path.getsize(pth_path)/(1024*1024), 2) if os.path.exists(pth_path) else 0,
            "has_index": os.path.exists(idx_path),
            "index_size_mb": round(os.path.getsize(idx_path)/(1024*1024), 2) if os.path.exists(idx_path) else 0,
            "kind": "singer",
        })
    for v in voices.list_custom_voices():
        models_list.append({
            "id": v["id"],
            "name": v["name"],
            "tagline": v.get("tagline", ""),
            "is_ready": v["is_ready"],
            "has_index": v["has_index"],
            "kind": "personal",
            "status": v.get("status"),
        })
    return JSONResponse(content={"models": models_list})


@app.get("/api/info")
async def get_system_info():
    import torch
    models_summary = []
    seen = set()
    for m_id, m in audio_processor.AVAILABLE_MODELS.items():
        if m["id"] in seen:
            continue
        seen.add(m["id"])
        pth_path = os.path.join(m["dir"], m["pth"])
        idx_path = os.path.join(m["dir"], m["index"])
        models_summary.append({
            "id": m["id"],
            "name": m["name"],
            "tagline": m["tagline"],
            "weights_present": os.path.exists(pth_path),
            "weights_size_mb": round(os.path.getsize(pth_path)/(1024*1024), 2) if os.path.exists(pth_path) else 0,
            "index_present": os.path.exists(idx_path),
            "index_size_mb": round(os.path.getsize(idx_path)/(1024*1024), 2) if os.path.exists(idx_path) else 0,
        })

    return {
        "model_name": "Arijit Singh, Sonu Nigam & KK RVC v2",
        "models": models_summary,
        "default_model": "arijit_singh",
        "torch_device": "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu"),
        "separation": {"vocals": separation.VOCAL_MODEL, "karaoke": separation.KARAOKE_MODEL, "dereverb": separation.DEREVERB_MODEL},
        "personal_voices": len(voices.list_custom_voices()),
        "seedvc_available": engines.seedvc_available(),
        "resources": resources.storage_report(OUTPUTS_DIR),
        "demucs_ready": True,
        "autotune_ready": True
    }


# ---------------------------------------------------------------------------
# Download helper: links download on the user's computer (YouTube blocks cloud servers)
# ---------------------------------------------------------------------------

def _helper_auth(request: Request):
    auth_header = request.headers.get("authorization", "")
    token = auth_header[7:] if auth_header.lower().startswith("bearer ") else ""
    if not helper_bridge.BRIDGE.check(token):
        raise HTTPException(status_code=401, detail="Unknown helper key")


def _helper_info(request: Request) -> dict:
    h = request.headers
    return {"name": h.get("x-helper-name"), "version": h.get("x-helper-version"),
            "platform": h.get("x-helper-platform"), "js": h.get("x-helper-js")}


def _public_base_url(request: Request) -> str:
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    if not request.headers.get("x-forwarded-proto") and not host.startswith(("localhost", "127.0.0.1")):
        proto = "https"  # tunnels (localtunnel, cloudflare) serve https
    return f"{proto}://{host.split(',')[0].strip()}"


@app.get("/api/helper/status")
async def helper_status(request: Request):
    _require_user(request)
    return helper_bridge.BRIDGE.status()


@app.get("/api/helper/download")
async def helper_download(request: Request):
    """The helper for the user's computer, preset with this server's address and key."""
    _require_user(request)
    data = helper_bridge.BRIDGE.package(_public_base_url(request))
    return Response(content=data, media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="Lyra Helper.zip"',
                             "Cache-Control": "no-store"})


@app.post("/api/helper/reset")
async def helper_reset(request: Request):
    """New key: helpers downloaded before stop working (use if config.json was shared)."""
    _require_user(request)
    helper_bridge.BRIDGE.reset_token()
    return helper_bridge.BRIDGE.status()


@app.get("/api/helper/poll")
async def helper_poll(request: Request, wait: float = 25.0):
    _helper_auth(request)
    task = await asyncio.to_thread(helper_bridge.BRIDGE.poll, wait, _helper_info(request))
    return {"task": task}


@app.post("/api/helper/tasks/{task_id}/progress")
async def helper_task_progress(task_id: str, request: Request):
    _helper_auth(request)
    body = await request.json()
    try:
        helper_bridge.BRIDGE.progress(task_id, body.get("message") or "", body.get("pct"))
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown task")
    return {"ok": True}


@app.post("/api/helper/tasks/{task_id}/error")
async def helper_task_error(task_id: str, request: Request):
    _helper_auth(request)
    body = await request.json()
    try:
        helper_bridge.BRIDGE.fail(task_id, body.get("message") or "Download failed on your computer")
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown task")
    return {"ok": True}


@app.post("/api/helper/tasks/{task_id}/result")
async def helper_task_result(task_id: str, request: Request, file: UploadFile = File(...), meta: str = Form("{}")):
    _helper_auth(request)
    try:
        save_dir = helper_bridge.BRIDGE.save_dir(task_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown task")
    os.makedirs(save_dir, exist_ok=True)
    ext = os.path.splitext(file.filename or "")[1].lower()
    ext = ext if re.match(r"^\.[a-z0-9]{2,5}$", ext) else ".bin"
    dest = os.path.join(save_dir, f"helper_download{ext}")
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        info = json.loads(meta or "{}")
    except Exception:
        info = {}
    try:
        helper_bridge.BRIDGE.finish(task_id, dest, info if isinstance(info, dict) else {})
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown task")
    return {"ok": True}


# ---------------------------------------------------------------------------
# ACE voices: train ACE-Step 1.5 to sing in a singer's voice (LoRA), used by engine "ace"
# ---------------------------------------------------------------------------

def _ace_voice_or_404(voice: str) -> str:
    if voice not in ace_voice.VOICES:
        raise HTTPException(status_code=404, detail="Unknown voice")
    return voice


@app.get("/api/ace_voices/{voice}")
async def ace_voice_status(voice: str):
    return ace_voice.status(_ace_voice_or_404(voice))


@app.post("/api/ace_voices/{voice}/songs")
async def ace_voice_add_songs(voice: str, request: Request, files: list[UploadFile] = File(...)):
    _require_user(request)
    _ace_voice_or_404(voice)
    added, tmp_dir = [], os.path.join(ace_voice.voice_dir(voice), "_incoming")
    os.makedirs(tmp_dir, exist_ok=True)
    for up in files[:60]:
        name = os.path.basename(up.filename or "song")
        if not name.lower().endswith(ace_voice.AUDIO_EXT):
            continue
        tmp = os.path.join(tmp_dir, f"{time.time_ns()}_{re.sub(r'[^A-Za-z0-9._-]', '_', name)}")
        with open(tmp, "wb") as f:
            shutil.copyfileobj(up.file, f)
        added.append(ace_voice.add_song(voice, tmp, name))
    return {"added": added, **ace_voice.status(voice)}


@app.delete("/api/ace_voices/{voice}/songs/{name}")
async def ace_voice_remove_song(voice: str, name: str, request: Request):
    _require_user(request)
    ace_voice.remove_song(_ace_voice_or_404(voice), name)
    return ace_voice.status(voice)


@app.post("/api/ace_voices/{voice}/train")
async def ace_voice_train(voice: str, request: Request):
    """Body: {epochs?: int (default 100) | preset?: quick|standard|best, restart?: bool}."""
    _require_user(request)
    _ace_voice_or_404(voice)
    try:
        body = await request.json()
    except Exception:
        body = {}
    epochs = ace_voice.EPOCH_PRESETS.get(body.get("preset") or "", 0) or int(body.get("epochs") or 100)
    try:
        return ace_voice.start_training(voice, epochs=max(10, min(400, epochs)), restart=bool(body.get("restart")))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/api/ace_voices/{voice}/import")
async def ace_voice_import(voice: str, request: Request):
    """Body: {url: YouTube playlist link, limit?: 40, train?: true, preset?: quick|standard|best}."""
    _require_user(request)
    _ace_voice_or_404(voice)
    body = await request.json()
    url = str(body.get("url") or "").strip()
    if not re.match(r"^https?://(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/", url) or "list=" not in url:
        raise HTTPException(status_code=400, detail="Paste a YouTube playlist link (it contains 'list=').")
    epochs = ace_voice.EPOCH_PRESETS.get(body.get("preset") or "standard", 100)
    try:
        return ace_voice.start_import(voice, url, limit=max(5, min(60, int(body.get("limit") or 40))),
                                      then_train=bool(body.get("train", True)), epochs=epochs)
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))


@app.post("/api/ace_voices/{voice}/stop")
async def ace_voice_stop(voice: str, request: Request):
    _require_user(request)
    ace_voice.stop_training(_ace_voice_or_404(voice))
    return ace_voice.status(voice)


@app.post("/api/ace_voices/{voice}/use_checkpoint")
async def ace_voice_use_checkpoint(voice: str, request: Request):
    _require_user(request)
    try:
        ace_voice.use_latest_checkpoint(_ace_voice_or_404(voice))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return ace_voice.status(voice)


# ---------------------------------------------------------------------------
# Make full song: ACE-Step 1.5 re-sings the converted song, then Arijit Singh sings the vocal
# ---------------------------------------------------------------------------

def _full_song_public(job_id: str, st: dict) -> dict:
    out = {k: st.get(k) for k in ("id", "status", "progress", "message", "created_at", "finished_at", "voice",
                                  "caption", "strength", "lyrics", "engine", "language", "mode")}
    if st.get("status") == "done":
        stamp = int(st.get("finished_at") or 0)
        base = f"/api/jobs/{job_id}/full_song/{st['id']}/media"
        out["urls"] = {k: f"{base}/{k}?t={stamp}" for k in full_song.MEDIA}
        out["download"] = {k: f"{base}/{k}?download=true&t={stamp}" for k in ("master_mp3", "master_wav")}
    return out


@app.get("/api/jobs/{job_id}/full_song")
async def full_song_list(job_id: str):
    job_dir = _find_job_dir(job_id, job_manager.get_job(job_id))
    return {"installed": full_song.installed(), "voice": "Arijit Singh", "ace_voice_ready": bool(ace_voice.lora_path("arijit")),
            "default_caption": full_song.default_caption(job_dir),
            "runs": [_full_song_public(job_id, st) for st in full_song.list_runs(job_dir)]}


@app.post("/api/jobs/{job_id}/full_song")
async def full_song_start(job_id: str, request: Request):
    """Body: {lyrics?: str (empty = the song's own lyrics), caption?: str, strength?: 0.1..1}."""
    _require_user(request)
    job_dir = _find_job_dir(job_id, job_manager.get_job(job_id))
    if not os.path.isdir(job_dir):
        raise HTTPException(status_code=404, detail="Song not found")
    try:
        body = await request.json()
    except Exception:
        body = {}
    try:
        st = full_song.start(job_dir, lyrics=str(body.get("lyrics") or ""), caption=str(body.get("caption") or ""),
                             strength=float(body.get("strength") or 0.7), mode=str(body.get("mode") or "auto"))
    except (RuntimeError, ValueError) as e:
        raise HTTPException(status_code=409, detail=str(e))
    return _full_song_public(job_id, st)


@app.get("/api/jobs/{job_id}/full_song/{run_id}")
async def full_song_status(job_id: str, run_id: str):
    job_dir = _find_job_dir(job_id, job_manager.get_job(job_id))
    try:
        st = full_song.read_status(full_song.run_dir(job_dir, run_id))
    except ValueError:
        st = {}
    if not st:
        raise HTTPException(status_code=404, detail="Not found")
    return _full_song_public(job_id, st)


@app.api_route("/api/jobs/{job_id}/full_song/{run_id}/media/{kind}", methods=["GET", "HEAD"])
async def full_song_media(job_id: str, run_id: str, kind: str, request: Request, download: bool = False):
    job_dir = _find_job_dir(job_id, job_manager.get_job(job_id))
    if kind not in full_song.MEDIA:
        raise HTTPException(status_code=404, detail="Not found")
    try:
        path = os.path.join(full_song.run_dir(job_dir, run_id), full_song.MEDIA[kind])
    except ValueError:
        raise HTTPException(status_code=404, detail="Not found")
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Not found")
    media = "audio/mpeg" if path.endswith(".mp3") else "audio/wav"
    title = re.sub(r"[^A-Za-z0-9 _-]+", "", ((job_manager.get_job(job_id) or {}).get("results") or {}).get("title") or "Lyra")[:50]
    return stream_audio_file(path, request, media, download=download,
                             download_filename=f"{title} - Full Song (Arijit Singh){os.path.splitext(path)[1]}")


# ---------------------------------------------------------------------------
# Reel Studio: put a converted song on a video and export a reel
# ---------------------------------------------------------------------------

def _reel_dir_or_404(reel_id: str) -> str:
    try:
        rdir = reel_studio.reel_dir(OUTPUTS_DIR, reel_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Reel not found")
    if not os.path.isdir(rdir):
        raise HTTPException(status_code=404, detail="Reel not found")
    return rdir


def _reel_public(meta: dict) -> dict:
    rid = meta.get("id")
    out = {k: meta.get(k) for k in ("id", "job_id", "status", "message", "width", "height", "fps", "duration",
                                     "has_audio", "title", "uploader", "source_url")}
    out["audios"] = meta.get("audios") or []
    ready = meta.get("status") == "ready"
    out["preview_url"] = f"/api/reels/{rid}/media/preview" if ready else ""
    out["filmstrip_url"] = f"/api/reels/{rid}/media/filmstrip" if ready else ""
    render = dict(meta.get("render") or {"status": "idle"})
    if render.get("status") == "done":
        stamp = int(render.get("finished_at", 0))
        render["url"] = f"/api/reels/{rid}/media/export?t={stamp}"
        render["download_url"] = f"/api/reels/{rid}/media/export?download=true&t={stamp}"
    out["render"] = render
    return out


@app.post("/api/reels")
async def create_reel(
    request: Request,
    url: Optional[str] = Form(None),
    video_file: Optional[UploadFile] = File(None),
    job_id: Optional[str] = Form(None),
):
    """Start importing a video for a reel: an Instagram post / reel link (or any yt-dlp link) or an upload."""
    _require_user(request)
    url = (url or "").strip()
    if not url and not isinstance(video_file, StarletteUploadFile):
        raise HTTPException(status_code=400, detail="Paste a video link or upload a video.")
    if url and not re.match(r"^https?://", url):
        raise HTTPException(status_code=400, detail="That doesn't look like a link.")
    reel_id, rdir = reel_studio.new_reel(OUTPUTS_DIR, job_id)
    upload_path = None
    if isinstance(video_file, StarletteUploadFile):
        upload_path = os.path.join(rdir, "_upload_" + os.path.basename(video_file.filename or "video.mp4").replace(" ", "_"))
        with open(upload_path, "wb") as f:
            shutil.copyfileobj(video_file.file, f)
    threading.Thread(target=reel_studio.import_video, args=(rdir,),
                     kwargs={"url": url or None, "upload_path": upload_path}, daemon=True).start()
    return _reel_public(reel_studio.read_meta(rdir))


@app.get("/api/reels/{reel_id}")
async def get_reel(reel_id: str):
    return _reel_public(reel_studio.read_meta(_reel_dir_or_404(reel_id)))


@app.api_route("/api/reels/{reel_id}/media/{kind}", methods=["GET", "HEAD"])
async def get_reel_media(reel_id: str, kind: str, request: Request, download: bool = False):
    rdir = _reel_dir_or_404(reel_id)
    meta = reel_studio.read_meta(rdir)
    if kind == "preview" and meta.get("preview"):
        return stream_audio_file(os.path.join(rdir, meta["preview"]), request, "video/mp4")
    if kind == "filmstrip" and os.path.exists(os.path.join(rdir, "filmstrip.jpg")):
        return FileResponse(os.path.join(rdir, "filmstrip.jpg"), media_type="image/jpeg")
    if kind == "export" and os.path.exists(os.path.join(rdir, "reel.mp4")):
        title = re.sub(r"[^A-Za-z0-9 _-]+", "", meta.get("title") or "")[:40].strip() or reel_id
        return stream_audio_file(os.path.join(rdir, "reel.mp4"), request, "video/mp4",
                                 download=download, download_filename=f"Lyra Reel - {title}.mp4")
    raise HTTPException(status_code=404, detail="Not found")


@app.get("/api/reels/song/{job_id}/{track}")
async def get_reel_song(job_id: str, track: str):
    """Waveform peaks and length of a song track, for the reel timeline."""
    if track not in reel_studio.SONG_TRACKS:
        raise HTTPException(status_code=404, detail="Unknown track")
    job = job_manager.get_job(job_id)
    path = reel_studio.song_file(_find_job_dir(job_id, job), track, for_render=False)
    if not path:
        raise HTTPException(status_code=404, detail="This track is not available for this song")
    return await asyncio.to_thread(reel_studio.song_peaks, path)


@app.post("/api/reels/{reel_id}/audio")
async def add_reel_audio(reel_id: str, request: Request, audio_file: UploadFile = File(...)):
    """Add your own audio file (any song, voice-over or sound effect, or a video's sound) to a reel."""
    _require_user(request)
    rdir = _reel_dir_or_404(reel_id)
    os.makedirs(os.path.join(rdir, "audio"), exist_ok=True)
    tmp = os.path.join(rdir, "audio", "_upload_" + re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(audio_file.filename or "audio")))
    with open(tmp, "wb") as f:
        shutil.copyfileobj(audio_file.file, f)
    try:
        entry = await asyncio.to_thread(reel_studio.add_audio, rdir, tmp, audio_file.filename or "Audio")
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return entry


@app.api_route("/api/reels/{reel_id}/audio/{audio_id}", methods=["GET", "HEAD"])
async def get_reel_audio(reel_id: str, audio_id: str, request: Request):
    """Preview copy (MP3) of an audio file added to a reel."""
    p = reel_studio.audio_file(_reel_dir_or_404(reel_id), audio_id, for_render=False)
    if not p:
        raise HTTPException(status_code=404, detail="Audio not found")
    return stream_audio_file(p, request, "audio/mpeg")


@app.get("/api/reels/{reel_id}/audio/{audio_id}/peaks")
async def get_reel_audio_peaks(reel_id: str, audio_id: str):
    p = reel_studio.audio_file(_reel_dir_or_404(reel_id), audio_id, for_render=True)
    if not p:
        raise HTTPException(status_code=404, detail="Audio not found")
    return await asyncio.to_thread(reel_studio.song_peaks, p)


@app.delete("/api/reels/{reel_id}/audio/{audio_id}")
async def delete_reel_audio(reel_id: str, audio_id: str, request: Request):
    _require_user(request)
    return {"removed": reel_studio.remove_audio(_reel_dir_or_404(reel_id), audio_id)}


@app.post("/api/reels/{reel_id}/render")
async def render_reel(reel_id: str, request: Request):
    """Render the editor project (JSON body) to an MP4 in the background."""
    _require_user(request)
    rdir = _reel_dir_or_404(reel_id)
    meta = reel_studio.read_meta(rdir)
    if meta.get("status") != "ready":
        raise HTTPException(status_code=400, detail="The video is still being prepared.")
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Send the project as JSON.")
    job_id = body.get("job_id") or meta.get("job_id")
    song_paths, song_durs = {}, {}
    for track in {s.get("track") for s in (body.get("songs") or [])}:
        p = reel_studio.audio_file(rdir, track or "", for_render=True)  # your own audio files
        if p:
            song_paths[track] = p
            song_durs[track] = reel_studio.probe_audio_duration(p)
    if job_id:
        job_dir = _find_job_dir(job_id, job_manager.get_job(job_id))
        for track in {s.get("track") for s in (body.get("songs") or [])}:
            if track in reel_studio.SONG_TRACKS:
                p = reel_studio.song_file(job_dir, track, for_render=True)
                if p:
                    song_paths[track] = p
                    song_durs[track] = reel_studio.probe_audio_duration(p)
    project = reel_studio.normalize_project(body, meta.get("duration") or 0.0, song_durs)
    try:
        status = reel_studio.start_render(rdir, project, song_paths)
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"render": status, "length": project["length"]}


@app.post("/api/reels/{reel_id}/render/cancel")
async def cancel_reel_render(reel_id: str, request: Request):
    _require_user(request)
    return {"cancelled": reel_studio.cancel_render(_reel_dir_or_404(reel_id))}


# Serve the built frontend (npm run build) from the same process, so a small
# machine doesn't need the Vite dev server running. API routes take priority.
FRONTEND_DIST = os.path.join(os.path.dirname(BASE_DIR), "frontend", "dist")
if os.path.isdir(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)
