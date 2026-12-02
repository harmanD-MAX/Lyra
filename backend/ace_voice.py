"""
ACE-Step voice LoRAs: teach ACE-Step 1.5 a singer's voice, so it sings in that voice itself.

    upload songs  ->  prepare (lyrics, captions, 30-60 s pieces; tools/ace_voice_prep.py)
                  ->  preprocess to ACE-Step tensors (train.py fixed --preprocess)
                  ->  train a LoRA (train.py fixed, checkpoints every few epochs, resumable)
                  ->  lora/ (adapter_config.json + adapter_model.safetensors)

Used by the "ACE · Arijit" engine (studio_pipeline) and Make full song (full_song).
Everything for a voice lives in one folder, on Google Drive when it is mounted so
training survives Colab restarts:  <root>/<voice id>/{songs,dataset,tensors,train,lora}.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from typing import List, Optional

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_EXT = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac")

VOICES = {
    "arijit": {
        "name": "Arijit Singh",
        "model_id": "arijit_singh",                 # Lyra singer this ACE voice belongs to
        "tag": "arijit voice",                      # trigger word in every caption
        "caption": "soulful emotional male vocals, soft breathy highs, romantic Bollywood Hindi song",
    },
}
EPOCH_PRESETS = {"quick": 60, "standard": 100, "best": 150}
PREP_VERSION = 2   # bump when tools/ace_voice_prep.py changes how pieces are made (rebuilds from saved lyrics)

_LOCK = threading.Lock()
_TRAINING = {"voice": None, "proc": None, "stop": False}


def _root() -> str:
    d = os.environ.get("LYRA_ACE_VOICES_DIR")
    if not d:
        drive = "/content/drive/MyDrive"
        d = os.path.join(drive, "lyra-voices", "ace") if os.path.isdir(drive) else os.path.join(BASE_DIR, "models", "ace_voices")
    os.makedirs(d, exist_ok=True)
    return d


def voice_dir(voice: str) -> str:
    if voice not in VOICES:
        raise KeyError(voice)
    d = os.path.join(_root(), voice)
    os.makedirs(os.path.join(d, "songs"), exist_ok=True)
    return d


def work_dir(voice: str) -> str:
    """
    Big, rebuildable training files (song pieces, converted tensors, checkpoints). They must sit
    inside ACE-Step's own folder: its trainer refuses paths outside the folder it runs in
    ("Path escapes safe root"). On Kaggle that folder is in /tmp, away from the 20 GB
    /kaggle/working limit. Songs, saved lyrics and the finished voice stay in voice_dir.
    Files from older layouts are moved here, so nothing is converted twice.
    """
    import full_song
    d = os.path.join(full_song.ACESTEP_DIR, "lyra_work", voice)
    if not os.path.isdir(os.path.join(d, "tensors")):
        olds = [os.path.join(_root(), voice)]
        if os.environ.get("LYRA_ACE_WORK_DIR"):
            olds.insert(0, os.path.join(os.environ["LYRA_ACE_WORK_DIR"], voice))
        for old in olds:
            if os.path.abspath(old) == os.path.abspath(d):
                continue
            parts = [x for x in ("dataset", "tensors", "train") if os.path.isdir(os.path.join(old, x))]
            if parts:
                os.makedirs(d, exist_ok=True)
                for x in parts:
                    if not os.path.exists(os.path.join(d, x)):
                        shutil.move(os.path.join(old, x), os.path.join(d, x))
                break
    os.makedirs(d, exist_ok=True)
    return d


def _free_gb(path: str) -> float:
    try:
        return shutil.disk_usage(path).free / 1e9
    except Exception:
        return 999.0


def _need_space(path: str, gb: float, what: str):
    free = _free_gb(path)
    if free < gb:
        raise RuntimeError(f"Not enough disk space to {what}: {free:.1f} GB free, about {gb:.0f} GB needed. "
                           "On Kaggle, keep big files out of /kaggle/working (restart Lyra with the latest "
                           "start-kaggle.sh), or delete old songs in My Songs.")


def voice_for_model(model_id: str) -> Optional[str]:
    return next((v for v, c in VOICES.items() if c["model_id"] == model_id), None)


def lora_path(voice: str) -> Optional[str]:
    """The trained LoRA folder, or None when this voice is not trained yet."""
    if voice not in VOICES:
        return None
    d = os.path.join(_root(), voice, "lora")
    ok = os.path.exists(os.path.join(d, "adapter_config.json")) and os.path.exists(os.path.join(d, "adapter_model.safetensors"))
    return d if ok else None


def caption_for(voice: str, extra: str = "") -> str:
    """Generation caption with the trigger word first, as in training."""
    cfg = VOICES[voice]
    return ", ".join(x for x in (cfg["tag"], extra or cfg["caption"]) if x)[:512]


# ---------------------------------------------------------------------------
# songs
# ---------------------------------------------------------------------------

def _safe_name(name: str) -> str:
    base, ext = os.path.splitext(os.path.basename(name or "song"))
    base = re.sub(r"[^\w\- ]+", "", base).strip()[:80] or "song"
    return base + (ext.lower() if ext.lower() in AUDIO_EXT else ".mp3")


def list_songs(voice: str) -> List[dict]:
    d = os.path.join(voice_dir(voice), "songs")
    out = []
    for f in sorted(os.listdir(d)):
        if f.lower().endswith(AUDIO_EXT):
            out.append({"name": f, "size_mb": round(os.path.getsize(os.path.join(d, f)) / 1e6, 1)})
    return out


def add_song(voice: str, src_path: str, name: str) -> str:
    d = os.path.join(voice_dir(voice), "songs")
    dest = os.path.join(d, _safe_name(name))
    base, ext = os.path.splitext(dest)
    n = 2
    while os.path.exists(dest):
        dest = f"{base} ({n}){ext}"
        n += 1
    shutil.move(src_path, dest)
    return os.path.basename(dest)


def remove_song(voice: str, name: str) -> bool:
    p = os.path.join(voice_dir(voice), "songs", os.path.basename(name))
    if os.path.isfile(p):
        os.remove(p)
        return True
    return False


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

def _status_path(voice: str) -> str:
    return os.path.join(voice_dir(voice), "status.json")


def read_status(voice: str) -> dict:
    try:
        with open(_status_path(voice)) as f:
            return json.load(f)
    except Exception:
        return {}


def _set(voice: str, **changes) -> dict:
    with _LOCK:
        st = read_status(voice)
        st.update(changes)
        st["updated_at"] = time.time()
        with open(_status_path(voice) + ".tmp", "w") as f:
            json.dump(st, f, indent=2)
        os.replace(_status_path(voice) + ".tmp", _status_path(voice))
        return st


def _list_checkpoints(d: str) -> List[tuple]:
    out = []
    if os.path.isdir(d):
        for name in os.listdir(d):
            m = re.match(r"^epoch_(\d+)", name)
            if m and _adapter_dir(os.path.join(d, name)):
                out.append((int(m.group(1)), os.path.join(d, name)))
    return sorted(out)


def _backup_dir(voice: str) -> str:
    """Latest training checkpoint, kept next to the songs (Google Drive on Colab, /kaggle/working
    on Kaggle) so training can continue after the session ends."""
    return os.path.join(voice_dir(voice), "progress_backup")


def _checkpoints(voice: str) -> List[tuple]:
    """[(epoch, path)] of saved training checkpoints, oldest first (the backup when none are here)."""
    here = _list_checkpoints(os.path.join(work_dir(voice), "train", "checkpoints"))
    return here or _list_checkpoints(_backup_dir(voice))


_BACKUP_LOCK = threading.Lock()


def _backup_latest(voice: str):
    """Copy the newest checkpoint to the backup folder (keeps only that one)."""
    with _BACKUP_LOCK:
        here = _list_checkpoints(os.path.join(work_dir(voice), "train", "checkpoints"))
        if not here:
            return
        epoch, src = here[-1]
        bdir = _backup_dir(voice)
        dest = os.path.join(bdir, os.path.basename(src))
        if os.path.isdir(dest):
            return
        size = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(src) for f in fs)
        os.makedirs(bdir, exist_ok=True)
        if _free_gb(bdir) * 1e9 < size * 1.5:
            logger.warning("Not enough space to back up the training checkpoint")
            return
        tmp = dest + ".tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.copytree(src, tmp)
        os.replace(tmp, dest)
        for name in os.listdir(bdir):  # only the newest is kept
            if name != os.path.basename(dest):
                shutil.rmtree(os.path.join(bdir, name), ignore_errors=True)
        logger.info(f"Training progress backed up (epoch {epoch}) to {dest}")


def _backup_quietly(voice: str):
    try:
        _backup_latest(voice)
    except Exception as e:
        logger.warning(f"Could not back up the training checkpoint: {e}")


def _restore_backup(voice: str):
    """New session: put the backed-up checkpoint back where ACE-Step can resume from it."""
    ck_dir = os.path.join(work_dir(voice), "train", "checkpoints")
    if _list_checkpoints(ck_dir):
        return
    backup = _list_checkpoints(_backup_dir(voice))
    if backup:
        os.makedirs(ck_dir, exist_ok=True)
        shutil.copytree(backup[-1][1], os.path.join(ck_dir, os.path.basename(backup[-1][1])))


def _log_tail(voice: str, lines: int = 14) -> List[str]:
    """Last lines of the most recently written process log (what is happening right now)."""
    d = os.path.join(voice_dir(voice), "logs")
    try:
        logs = [os.path.join(d, f) for f in os.listdir(d) if f.endswith(".log")]
        latest = max(logs, key=os.path.getmtime)
        with open(latest, errors="ignore") as f:
            out = [re.sub(r"\x1b\[[0-9;]*m|\[\d*m", "", ln.rstrip()) for ln in f.readlines()[-lines:]]
        return [ln[:220] for ln in out if ln.strip()]
    except Exception:
        return []


def _recover_finished(voice: str):
    """A run that finished (final adapter on disk) but was not installed: install it now."""
    final = _adapter_dir(os.path.join(work_dir(voice), "train", "final"))
    if not final:
        return
    current = lora_path(voice)
    newer = not current or os.path.getmtime(os.path.join(final, "adapter_model.safetensors")) > \
        os.path.getmtime(os.path.join(current, "adapter_model.safetensors")) + 1
    if newer:
        _install_lora(voice, final)
        _set(voice, state="ready", progress=100, message=f"{VOICES[voice]['name']} voice is ready",
             trained_at=os.path.getmtime(final))


def status(voice: str) -> dict:
    running = _TRAINING["voice"] == voice
    if not running:
        try:
            _recover_finished(voice)
        except Exception as e:
            logger.warning(f"Could not recover the finished voice: {e}")
    st = read_status(voice)
    if st.get("state") in ("preparing", "training", "downloading") and not running:
        st["state"] = "interrupted"  # e.g. Colab restarted mid-training
        st["message"] = "Training was interrupted. Continue to pick up from the last checkpoint."
    ck = _checkpoints(voice)
    return {
        "voice": voice, "name": VOICES[voice]["name"], "ready": bool(lora_path(voice)),
        "state": st.get("state") or ("ready" if lora_path(voice) else "new"),
        "progress": st.get("progress", 0), "message": st.get("message", ""),
        "epochs": st.get("epochs"), "epoch": st.get("epoch") or (ck[-1][0] if ck else 0),
        "pieces": st.get("pieces"), "skipped": st.get("skipped") or [],
        "songs": list_songs(voice), "checkpoints": [e for e, _ in ck],
        "trained_at": st.get("trained_at"), "running": running,
        "download_total": st.get("download_total"), "downloaded": st.get("downloaded"),
        "download_errors": st.get("download_errors") or [],
        "playlist_skipped": st.get("playlist_skipped") or [],
        "log_tail": _log_tail(voice),
    }


# ---------------------------------------------------------------------------
# training
# ---------------------------------------------------------------------------

def _song_meta(path: str) -> dict:
    """Tempo and key for a song's caption (Lyra's own analysis)."""
    try:
        import librosa
        import melody
        y, sr = librosa.load(path, sr=22050, mono=True, duration=240)
        tonic, mode, conf = melody.detect_key_from_audio(y, sr)
        return {"bpm": float(melody.detect_tempo(y, sr)), "key": melody.key_name(tonic, mode) if conf > 0.3 else ""}
    except Exception:
        return {}


# ---------------------------------------------------------------------------
# songs from a YouTube playlist
# ---------------------------------------------------------------------------

SKIP_WORDS = ("slowed", "reverb", "lofi", "lo-fi", "mashup", "jukebox", "nonstop", "non-stop", "live", "concert",
              "8d", "remix", "karaoke", "instrumental", "cover", "reprise", "dj ", "sped up", "teaser", "trailer",
              "reaction", "status", "ringtone", "shorts")


def _playlist_entries(url: str) -> List[dict]:
    """Videos of a YouTube playlist (title, url, duration), without downloading anything."""
    import yt_dlp
    import audio_processor
    opts = audio_processor._get_yt_dlp_opts()
    opts.update({"extract_flat": "in_playlist", "noplaylist": False, "skip_download": True, "quiet": True})
    opts.pop("postprocessors", None)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    out = []
    for e in (info or {}).get("entries") or []:
        if not e or not e.get("id"):
            continue
        out.append({"title": e.get("title") or e["id"], "duration": e.get("duration") or 0,
                    "url": f"https://www.youtube.com/watch?v={e['id']}"})
    return out


def _usable(entry: dict) -> Optional[str]:
    """Why a playlist video is not a clean solo studio song, or None if it looks fine."""
    t = (entry.get("title") or "").lower()
    word = next((w for w in SKIP_WORDS if w in t), None)
    if word:
        return f"looks like a '{word.strip()}' version"
    d = entry.get("duration") or 0
    if d and d > 600:
        return "longer than 10 minutes (a jukebox?)"
    if d and d < 60:
        return "shorter than a minute"
    return None


def _download_one(entry: dict, work: str) -> str:
    """Audio of one video as a file: through the user's download helper when it is running
    (YouTube blocks cloud servers), else on the server."""
    import helper_bridge
    os.makedirs(work, exist_ok=True)
    if helper_bridge.BRIDGE.is_online():
        got = helper_bridge.BRIDGE.request({"kind": "url", "url": entry["url"]}, work, timeout=600)
        return got["path"]
    import yt_dlp
    import audio_processor
    opts = audio_processor._get_yt_dlp_opts(os.path.join(work, "dl.%(ext)s"))
    opts.pop("postprocessors", None)
    opts.pop("postprocessor_args", None)
    opts["format"] = "bestaudio/best"
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.extract_info(entry["url"], download=True)
    files = [os.path.join(work, f) for f in os.listdir(work) if f.startswith("dl.") and not f.endswith(".part")]
    if not files:
        raise RuntimeError("nothing was downloaded")
    return max(files, key=os.path.getsize)


def start_import(voice: str, url: str, limit: int = 40, then_train: bool = True, epochs: int = 100) -> dict:
    """Download up to `limit` songs from a YouTube playlist into this voice, then (optionally) train."""
    import full_song
    with _LOCK:
        if _TRAINING["voice"]:
            raise RuntimeError("This voice is already downloading or training.")
        _TRAINING.update(voice=voice, proc=None, stop=False)
    _set(voice, state="downloading", progress=0, message="Reading the playlist...", epochs=int(epochs),
         started_at=time.time(), download_errors=[])
    threading.Thread(target=_import, args=(voice, url, int(limit), then_train, int(epochs), full_song),
                     daemon=True).start()
    return status(voice)


def _import(voice: str, url: str, limit: int, then_train: bool, epochs: int, full_song):
    import helper_bridge
    import song_source
    vdir = voice_dir(voice)
    errors = []
    try:
        entries = _playlist_entries(url)
        if not entries:
            raise RuntimeError("No videos found in that playlist (is it public?).")
        have = {os.path.splitext(s["name"])[0].lower() for s in list_songs(voice)}
        picked, skipped = [], []
        for e in entries:
            why = _usable(e)
            name = _safe_name(e["title"] + ".mp3")
            if why:
                skipped.append({"song": e["title"], "why": why})
            elif os.path.splitext(name)[0].lower() in have:
                skipped.append({"song": e["title"], "why": "already added"})
            else:
                picked.append(e)
            if len(picked) >= limit:
                break
        via = "your computer (download helper)" if helper_bridge.BRIDGE.is_online() else "the server"
        _set(voice, message=f"Downloading {len(picked)} songs through {via}...", download_total=len(picked),
             downloaded=0, playlist_skipped=skipped)
        got = 0
        for i, e in enumerate(picked):
            if _TRAINING["stop"]:
                raise InterruptedError()
            _set(voice, progress=int(100 * i / max(1, len(picked))),
                 message=f"Downloading song {i + 1} of {len(picked)}: {e['title'][:50]}")
            work = os.path.join(vdir, "_incoming", f"dl_{i}")
            try:
                src = _download_one(e, work)
                mp3 = os.path.join(vdir, "_incoming", f"song_{i}.mp3")
                subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-vn", "-ac", "2", "-ar", "44100",
                                "-b:a", "256k", mp3], capture_output=True, check=True)
                add_song(voice, mp3, e["title"] + ".mp3")
                got += 1
                _set(voice, downloaded=got)
            except Exception as ex:
                msg = str(ex)
                errors.append({"song": e["title"], "why": msg[:160]})
                _set(voice, download_errors=errors)
                if song_source.is_bot_block(msg) and not helper_bridge.BRIDGE.is_online():
                    raise RuntimeError("YouTube blocked this server's downloads. Start the download helper on your "
                                       "computer (under the link box: 'Download through your computer'), then "
                                       f"press Download & train again. {got} songs were saved so far.")
            finally:
                shutil.rmtree(work, ignore_errors=True)
        total = len(list_songs(voice))
        if not then_train:
            _set(voice, state="new" if not lora_path(voice) else "ready", progress=100,
                 message=f"Downloaded {got} songs ({len(errors)} failed). You now have {total} songs.")
            return
        if total < 5:
            raise RuntimeError(f"Only {total} songs could be downloaded; at least 5 are needed to train.")
        _set(voice, message=f"Downloaded {got} songs. Starting training...")
    except InterruptedError:
        _set(voice, state="stopped", message="Download stopped. The songs downloaded so far are kept.")
        _TRAINING.update(voice=None, proc=None, stop=False)
        return
    except Exception as e:
        logger.error(f"Playlist import failed: {e}", exc_info=True)
        _set(voice, state="error", message=str(e)[:600])
        _TRAINING.update(voice=None, proc=None, stop=False)
        return
    # continue straight into training (this thread keeps the voice marked busy)
    _set(voice, state="preparing", progress=0)
    _train(voice, epochs, False, full_song)


def start_training(voice: str, epochs: int = 100, restart: bool = False) -> dict:
    import full_song
    with _LOCK:
        if _TRAINING["voice"]:
            raise RuntimeError("A voice is already training. Wait for it, or stop it first.")
        if _TRAINING.get("busy_generation"):
            raise RuntimeError("The GPU is busy making a song. Try again when it finishes.")
        songs = list_songs(voice)
        if len(songs) < 5:
            raise RuntimeError("Add at least 5 songs (15-30 clean studio songs work best).")
        _TRAINING.update(voice=voice, proc=None, stop=False)
    _set(voice, state="preparing", progress=0, message="Starting...", epochs=int(epochs), started_at=time.time())
    threading.Thread(target=_train, args=(voice, int(epochs), restart, full_song), daemon=True).start()
    return status(voice)


def _end_group(proc, grace: float = 15.0):
    """
    End a process and everything it started. ACE-Step's multi-GPU training starts one worker per
    GPU; ending only the main process leaves those running (and Lyra waiting for them). Each
    process Lyra starts leads its own process group, so the whole group is ended; anything still
    alive after `grace` seconds is killed.
    """
    import signal
    if not proc or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except Exception:
        proc.terminate()

    def force():
        time.sleep(grace)
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except Exception:
            pass
    threading.Thread(target=force, daemon=True).start()


def stop_training(voice: str) -> bool:
    if _TRAINING["voice"] != voice:
        return False
    _TRAINING["stop"] = True
    for proc in [_TRAINING.get("proc")] + list(_TRAINING.get("procs") or []):
        _end_group(proc)
    return True


def use_latest_checkpoint(voice: str) -> dict:
    """Use the newest checkpoint as the voice (e.g. training was stopped early)."""
    ck = _checkpoints(voice)
    if not ck:
        raise RuntimeError("No training checkpoint saved yet.")
    _install_lora(voice, ck[-1][1])
    return _set(voice, state="ready", message=f"Using the voice from epoch {ck[-1][0]}", trained_at=time.time())


def _adapter_dir(d: str) -> Optional[str]:
    """Folder holding adapter_config.json + adapter_model.safetensors: `d` itself, or `d/adapter`
    (ACE-Step saves there when the flat save is unavailable, e.g. two-GPU training)."""
    for cand in (d, os.path.join(d, "adapter")):
        if os.path.exists(os.path.join(cand, "adapter_model.safetensors")) and \
                os.path.exists(os.path.join(cand, "adapter_config.json")):
            return cand
    return None


def _install_lora(voice: str, src_dir: str):
    src_dir = _adapter_dir(src_dir) or src_dir
    dest = os.path.join(voice_dir(voice), "lora")
    tmp = dest + ".tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    for f in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copy2(os.path.join(src_dir, f), os.path.join(tmp, f))
    shutil.rmtree(dest, ignore_errors=True)
    os.replace(tmp, dest)


def _gpu_count() -> int:
    """GPUs to train on (all of them; LYRA_TRAIN_GPUS overrides)."""
    if os.environ.get("LYRA_TRAIN_GPUS"):
        return max(1, int(os.environ["LYRA_TRAIN_GPUS"]))
    try:
        out = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True, timeout=10).stdout
        return max(1, sum(1 for line in out.splitlines() if line.startswith("GPU ")))
    except Exception:
        return 1


def _run_parallel(jobs: List[tuple], cwd: str, monitor, log_dir: str) -> List[tuple]:
    """
    Run one process per GPU at the same time. jobs: [(cmd, gpu index)]. Each sees only its GPU
    (CUDA_VISIBLE_DEVICES). monitor() is called every 2 s for progress. Returns [(exit code, last lines)].
    """
    os.makedirs(log_dir, exist_ok=True)
    procs, logs = [], []
    for k, (cmd, gpu) in enumerate(jobs):
        env = dict(os.environ)
        env["PATH"] = os.path.expanduser("~/.local/bin") + os.pathsep + env.get("PATH", "")
        env["CUDA_VISIBLE_DEVICES"] = str(gpu)
        env.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
        env["MPLBACKEND"] = "Agg"  # Jupyter/Kaggle set an inline backend these environments lack
        log = open(os.path.join(log_dir, f"gpu{gpu}_{k}.log"), "w")
        logs.append(log)
        procs.append(subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                      start_new_session=True,  # own process group: Stop ends its workers too
                                      stderr=subprocess.STDOUT))
    _TRAINING["procs"] = procs
    try:
        while any(p.poll() is None for p in procs):
            monitor()
            if _TRAINING["stop"]:
                for p in procs:
                    if p.poll() is None:
                        _end_group(p)
            time.sleep(2)
        monitor()
    finally:
        _TRAINING["procs"] = []
        for log in logs:
            log.close()
    out = []
    for p, log in zip(procs, logs):
        try:
            with open(log.name, errors="ignore") as f:
                tail = "".join(f.readlines()[-30:])
        except Exception:
            tail = ""
        out.append((p.returncode, tail))
    return out


def _lyrics_cache_key(cache_dir: str, path: str) -> str:
    """Same file name tools/ace_voice_prep.py uses for a song's cached lyrics."""
    return os.path.join(cache_dir, f"{os.path.basename(path)}.{os.stat(path).st_size}.json")


def _final_tensors(tensors: str) -> int:
    if not os.path.isdir(tensors):
        return 0
    return sum(1 for f in os.listdir(tensors) if f.endswith(".pt") and not f.endswith(".tmp.pt"))


def _run(voice: str, cmd: List[str], cwd: str, on_line) -> tuple:
    env = dict(os.environ)
    env["PATH"] = os.path.expanduser("~/.local/bin") + os.pathsep + env.get("PATH", "")
    env.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    env["MPLBACKEND"] = "Agg"  # Jupyter/Kaggle set an inline backend these environments lack
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            start_new_session=True,  # own process group: Stop ends the per-GPU workers too
                            stderr=subprocess.STDOUT, text=True, bufsize=1)
    _TRAINING["proc"] = proc
    tail = []
    log_dir = os.path.join(voice_dir(voice), "logs")
    os.makedirs(log_dir, exist_ok=True)
    with open(os.path.join(log_dir, "current.log"), "w") as log:
        for line in proc.stdout:
            line = line.rstrip()
            tail = (tail + [line])[-40:]
            log.write(line + "\n")
            log.flush()
            on_line(line)
    return proc.wait(), "\n".join(tail)


def _train(voice: str, epochs: int, restart: bool, full_song):
    import audio_processor
    vdir = voice_dir(voice)
    cfg = VOICES[voice]
    ace = full_song.ACESTEP_DIR
    py = full_song._venv_python()
    wdir = work_dir(voice)
    dataset, tensors, train_dir = (os.path.join(wdir, d) for d in ("dataset", "tensors", "train"))
    stage = {"now": "getting ready"}
    try:
        full_song.ensure_installed(lambda **kw: _set(voice, message=kw.get("message", ""), progress=1))
        audio_processor.unload_vc_cache()
        audio_processor.clear_memory()
        if restart:
            for d in (dataset, tensors, train_dir):
                shutil.rmtree(d, ignore_errors=True)

        # 1. prepare: lyrics, captions, pieces (only when songs changed or never done)
        songs_now = [s["name"] for s in list_songs(voice)]
        st = read_status(voice)
        if (not os.path.exists(os.path.join(dataset, "dataset.json")) or st.get("prepared_songs") != songs_now
                or st.get("prep_version") != PREP_VERSION):
            shutil.rmtree(dataset, ignore_errors=True)
            shutil.rmtree(tensors, ignore_errors=True)
            stage["now"] = "reading the lyrics"
            _set(voice, state="preparing", progress=2, message="Analysing tempo and key of each song...")
            cache_dir = os.path.join(vdir, "lyrics_cache")
            os.makedirs(cache_dir, exist_ok=True)

            def meta_of(name):
                p = os.path.join(vdir, "songs", name)
                key = _lyrics_cache_key(cache_dir, p)[:-5] + ".meta.json"
                if os.path.exists(key):
                    with open(key) as f:
                        return {"path": p, "name": name, **json.load(f)}
                m = _song_meta(p)
                with open(key, "w") as f:
                    json.dump(m, f)
                return {"path": p, "name": name, **m}
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=max(1, min(4, os.cpu_count() or 1))) as pool:
                songs = list(pool.map(meta_of, songs_now))
            if _TRAINING["stop"]:
                raise InterruptedError()

            # lyrics: with several GPUs, each reads its share of the songs at the same time
            gpus = _gpu_count()
            todo = [sg for sg in songs if not os.path.exists(_lyrics_cache_key(cache_dir, sg["path"]))]
            if gpus > 1 and len(todo) > 1:
                jobs = []
                for g in range(gpus):
                    part = todo[g::gpus]
                    if not part:
                        continue
                    part_req = os.path.join(vdir, f"_lyrics_gpu{g}.json")
                    with open(part_req, "w") as f:
                        json.dump({"songs": part, "out_dir": dataset, "language": "hi", "cache_dir": cache_dir,
                                   "transcribe_only": True}, f)
                    jobs.append(([py, os.path.join(BASE_DIR, "tools", "ace_voice_prep.py"), part_req], g))

                def lyrics_progress():
                    done = sum(1 for sg in songs if os.path.exists(_lyrics_cache_key(cache_dir, sg["path"])))
                    _set(voice, progress=3 + 20 * done // max(1, len(songs)),
                         message=f"Reading lyrics on {gpus} GPUs: {done}/{len(songs)} songs")
                _run_parallel(jobs, ace, lyrics_progress, os.path.join(vdir, "logs"))
                if _TRAINING["stop"]:
                    raise InterruptedError()
            req = {"songs": songs, "out_dir": dataset, "tag": cfg["tag"], "caption": cfg["caption"], "language": "hi",
                   "cache_dir": os.path.join(vdir, "lyrics_cache")}
            os.makedirs(dataset, exist_ok=True)
            req_path = os.path.join(dataset, "_request.json")
            with open(req_path, "w") as f:
                json.dump(req, f)

            def prep_line(line):
                m = re.match(r"^LYRA_PROGRESS (\d+) (.*)$", line)
                if m:
                    _set(voice, progress=3 + int(m.group(1)) * 22 // 100, message=m.group(2))
            rc, tail = _run(voice, [py, os.path.join(BASE_DIR, "tools", "ace_voice_prep.py"), req_path], ace, prep_line)
            if _TRAINING["stop"]:
                raise InterruptedError()
            try:
                with open(os.path.join(dataset, "prep_report.json")) as f:
                    report = json.load(f)
            except Exception:
                raise RuntimeError("Preparing the songs failed: " + tail[-500:])
            if report.get("pieces", 0) < 10:
                raise RuntimeError(f"Only {report.get('pieces', 0)} usable pieces were found. Add more clean songs "
                                   "where he sings most of the time.")
            _set(voice, pieces=report["pieces"], skipped=report.get("skipped", []), prepared_songs=songs_now,
                 prep_version=PREP_VERSION)

        # 2. preprocess to tensors (VAE + text encoder, then DiT encoder); pieces already
        #    converted are skipped, and with several GPUs each converts its share at the same time
        with open(os.path.join(dataset, "dataset.json"), encoding="utf-8") as f:
            ds = json.load(f)
        pieces = len(ds.get("samples", []))
        if _final_tensors(tensors) < pieces:
            stage["now"] = "converting the pieces"
            _need_space(wdir, max(3.0, pieces * 0.03), "convert the pieces")
            gpus = _gpu_count()
            os.makedirs(tensors, exist_ok=True)
            base_cmd = [py, "train.py", "--yes", "fixed", "--checkpoint-dir", os.path.join(ace, "checkpoints"),
                        "--model-variant", "turbo", "--preprocess", "--audio-dir", dataset,
                        "--tensor-output", tensors, "--max-duration", "90",
                        # required by ACE-Step's option checker even when only converting
                        # (it returns before training); the same folders training uses
                        "--dataset-dir", tensors, "--output-dir", train_dir]
            note = f" on {gpus} GPUs" if gpus > 1 else ""

            def convert_progress():
                # ACE-Step converts in two passes: first every piece gets a .tmp.pt (audio + text),
                # then each becomes its final .pt (DiT encoder). Count both, so it never sits at 0.
                done = _final_tensors(tensors)
                first = sum(1 for f in os.listdir(tensors) if f.endswith(".tmp.pt")) if os.path.isdir(tensors) else 0
                if done == 0 and first == 0:
                    msg = f"Converting the pieces for training{note}: loading the models..."
                else:
                    msg = (f"Converting the pieces for training{note}: first pass {min(first + done, pieces)}/{pieces}"
                           f" · finished {done}/{pieces}")
                half = (min(first + done, pieces) + done) / 2.0
                _set(voice, state="preparing", progress=26 + int(13 * half / max(1, pieces)), message=msg)
            convert_progress()
            if gpus > 1:
                jobs = []
                for g in range(gpus):
                    part = {"metadata": ds.get("metadata", {}), "samples": ds["samples"][g::gpus]}
                    part_path = os.path.join(dataset, f"_part_gpu{g}.json")
                    with open(part_path, "w", encoding="utf-8") as f:
                        json.dump(part, f, ensure_ascii=False)
                    jobs.append((base_cmd + ["--dataset-json", part_path], g))
                results = _run_parallel(jobs, ace, convert_progress, os.path.join(vdir, "logs"))
                tail = "\n".join(t for _, t in results)
            else:
                rc, tail = _run(voice, base_cmd + ["--dataset-json", os.path.join(dataset, "dataset.json")],
                                ace, lambda line: None)
            if _TRAINING["stop"]:
                raise InterruptedError()
            if _final_tensors(tensors) == 0:
                raise RuntimeError("Converting the pieces failed: " + tail[-500:])
        # half-finished intermediates (from a stop) would be picked up as training samples
        for f in os.listdir(tensors):
            if f.endswith(".tmp.pt"):
                os.remove(os.path.join(tensors, f))

        # 3. train (resumes from the last checkpoint when there is one)
        stage["now"] = "training"
        _need_space(wdir, 3.0, "train (checkpoints)")
        _set(voice, state="training", progress=40, message="Training the voice...")
        cmd = [py, "train.py", "--yes", "fixed", "--checkpoint-dir", os.path.join(ace, "checkpoints"),
               "--model-variant", "turbo", "--dataset-dir", tensors, "--output-dir", train_dir, "--epochs", str(epochs),
               "--rank", "64", "--alpha", "128", "--lr", "1e-4", "--shift", "3.0",
               "--save-every", "5", "--gradient-checkpointing", "--offload-encoder"]
        gpus = _gpu_count()
        if gpus > 1:  # e.g. Kaggle T4 x2: train on all of them (DDP), close to twice as fast
            cmd += ["--num-devices", str(gpus), "--strategy", "ddp"]
        _restore_backup(voice)
        ck = _list_checkpoints(os.path.join(train_dir, "checkpoints"))
        if ck:
            cmd += ["--resume-from", ck[-1][1]]

        times = []  # seconds per finished epoch, for the time-left estimate
        marks = []  # (time, epoch) at each saved checkpoint

        def report(e: int, total: int):
            left = ""
            if times:
                recent = times[-5:]
                secs = sum(recent) / len(recent) * max(0, total - e)
                left = f" · about {int(secs // 3600)}h {int(secs % 3600 // 60):02d}m left"
            elif e < total:
                nxt = (e // 5 + 1) * 5  # ACE-Step reports when it saves a checkpoint, every 5 epochs
                left = f" · time left shows at epoch {min(nxt, total)}"
            gpu_note = f" on {gpus} GPUs" if gpus > 1 else ""
            _set(voice, epoch=e, progress=40 + int(58 * e / max(1, total)),
                 message=f"Training the voice{gpu_note}: epoch {e} of {total}{left}")

        def train_line(line):
            # the clock starts when training starts or resumes, so the first checkpoint gives a speed
            resumed = re.search(r"Resumed from epoch (\d+)", line)
            if resumed:
                marks[:] = [(time.time(), int(resumed.group(1)))]
                report(int(resumed.group(1)), epochs)
                return
            if "Starting training" in line and not marks:
                marks.append((time.time(), 0))
                report(0, epochs)
                return
            ck_line = re.search(r"checkpoint saved to .*\(epoch (\d+), step \d+\)", line, re.IGNORECASE)
            if ck_line:
                e = int(ck_line.group(1))
                marks.append((time.time(), e))
                if len(marks) >= 2 and marks[-1][1] > marks[-2][1]:
                    per = (marks[-1][0] - marks[-2][0]) / (marks[-1][1] - marks[-2][1])
                    times.extend([per] * (marks[-1][1] - marks[-2][1]))
                report(e, epochs)
                # keep a copy where it survives the session ending (Drive / /kaggle/working)
                threading.Thread(target=_backup_quietly, args=(voice,), daemon=True).start()
                return
            done = re.search(r"\[OK\] Epoch (\d+)/(\d+) in ([\d.]+)s", line)
            if done:
                times.append(float(done.group(3)))
            m = re.search(r"Epoch (\d+)/(\d+)", line)
            if m:
                report(int(m.group(1)), int(m.group(2)))
        rc, tail = _run(voice, cmd, ace, train_line)
        if _TRAINING["stop"]:
            raise InterruptedError()
        final = os.path.join(train_dir, "final")
        if rc != 0 or not _adapter_dir(final):
            if "out of memory" in tail.lower():
                raise RuntimeError("The GPU ran out of memory while training. Use Kaggle or a bigger GPU, "
                                   "or continue (it resumes from the last checkpoint).")
            raise RuntimeError("Training stopped: " + tail[-500:])
        _install_lora(voice, final)
        _set(voice, state="ready", progress=100, message=f"{cfg['name']} voice is ready", trained_at=time.time())
    except InterruptedError:
        ck = _checkpoints(voice)
        kept = {
            "reading the lyrics": "Lyrics already read are saved; the rest are read when you train again.",
            "converting the pieces": "All lyrics are saved; Prepare & train goes straight to converting.",
            "training": "You can continue it" + (" or use the last checkpoint." if ck else "."),
        }.get(stage["now"], "")
        _set(voice, state="stopped", message=f"Stopped by you while {stage['now']}. {kept}".strip())
    except Exception as e:
        logger.error(f"ACE voice training failed: {e}", exc_info=True)
        msg = str(e)
        if "no space left" in msg.lower():
            msg = ("The disk is full. On Kaggle only about 20 GB fit in /kaggle/working; restart Lyra with the "
                   "latest start-kaggle.sh (it keeps big training files in /tmp), then continue.")
        _set(voice, state="error", message=msg[:600])
    finally:
        if stage["now"] == "training":
            _backup_quietly(voice)  # whatever happened, keep the newest checkpoint safe
        _TRAINING.update(voice=None, proc=None, stop=False)
        try:
            audio_processor.clear_memory()
        except Exception:
            pass
