"""
Seed-VC voice training: teach Seed-VC a singer's real voice from their songs.

    YouTube playlist (or uploaded songs)
      -> download                      songs/                  (kept; skipped if already there)
      -> clean vocal                   separation: de-reverb, and vocal/chorus removal when the
                                       song is not already a cappella
      -> 2-25 s clips at pauses        clips/  + prep.json     (kept; each song is prepared once)
      -> fine-tune Seed-VC             <seed-vc>/runs/lyra_<id> (checkpoint every 500 steps)
      -> backed up after every save    progress_backup/        (so a new Kaggle session resumes)
      -> installed                     <voice>/seedvc/ft_model.pth + config, and a voice sample
                                       (reference.wav) built from the clips

Everything except the run folder lives in the voice's model folder (/kaggle/working on Kaggle).
After training, the Seed-VC engine sings with this fine-tuned model (engines.seedvc_checkpoint).
"""

import glob
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from typing import List, Optional

import numpy as np
import soundfile as sf

import engines

logger = logging.getLogger(__name__)

STEP_PRESETS = {"quick": 2000, "standard": 3500, "best": 5000}
DEFAULT_SONGS = 25          # about 60-80 minutes of clean singing from a cappella songs
SAVE_EVERY = 500
CLIP_MIN, CLIP_MAX = 2.0, 25.0
ACAPPELLA_WORDS = ("vocals only", "vocal only", "without music", "acapella", "a cappella", "a capella",
                   "acappella", "no music", "only vocals")
SKIP_WORDS = ("slowed", "reverb", "lofi", "lo-fi", "mashup", "jukebox", "nonstop", "non-stop", "live", "concert",
              "8d", "remix", "karaoke", "instrumental", "cover", "reprise", "dj ", "sped up", "teaser", "trailer",
              "reaction", "status", "ringtone", "shorts", "duet")
AUDIO_EXT = (".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac")

_LOCK = threading.Lock()
_JOB = {"voice": None, "proc": None, "stop": False}


# ---------------------------------------------------------------------------
# folders and status
# ---------------------------------------------------------------------------

def _info(model_id: str) -> dict:
    import audio_processor
    info = audio_processor.resolve_model_info(model_id)
    if info["id"] != model_id:
        raise KeyError(model_id)
    return info


def voice_dir(model_id: str) -> str:
    d = os.path.join(_info(model_id)["dir"], "seedvc_training")
    for sub in ("songs", "clips"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    return d


def _run_name(model_id: str) -> str:
    return f"lyra_{model_id}"


def _run_dir(model_id: str) -> str:
    return os.path.join(engines.SEEDVC_DIR, "runs", _run_name(model_id))


def _status_path(model_id: str) -> str:
    return os.path.join(voice_dir(model_id), "status.json")


def read_status(model_id: str) -> dict:
    try:
        with open(_status_path(model_id)) as f:
            return json.load(f)
    except Exception:
        return {}


def _set(model_id: str, **changes) -> dict:
    with _LOCK:
        st = read_status(model_id)
        st.update(changes)
        st["updated_at"] = time.time()
        tmp = _status_path(model_id) + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=2)
        os.replace(tmp, _status_path(model_id))
        return st


def _log(model_id: str, line: str):
    with open(os.path.join(voice_dir(model_id), "train.log"), "a", encoding="utf-8") as f:
        f.write(line.rstrip() + "\n")


def _log_tail(model_id: str, n: int = 40) -> List[str]:
    p = os.path.join(voice_dir(model_id), "train.log")
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            return [l.rstrip() for l in f.readlines()[-n:]]
    except Exception:
        return []


def songs(model_id: str) -> List[str]:
    d = os.path.join(voice_dir(model_id), "songs")
    return sorted(f for f in os.listdir(d) if f.lower().endswith(AUDIO_EXT))


def _songs_meta(model_id: str) -> dict:
    try:
        with open(os.path.join(voice_dir(model_id), "songs_meta.json")) as f:
            return json.load(f)
    except Exception:
        return {}


def add_uploads(model_id: str, files: List[tuple], has_music: bool) -> int:
    """
    Recordings uploaded from the browser ([(temp path, original name)]). They are converted to
    44.1 kHz and marked as with / without music, so preparation knows whether to separate them.
    """
    vdir = voice_dir(model_id)
    meta = _songs_meta(model_id)
    added = 0
    for src, name in files:
        base = re.sub(r"[^\w\- ]+", "", os.path.splitext(os.path.basename(name or "take"))[0]).strip()[:80] or "take"
        dest = os.path.join(vdir, "songs", f"{base}.mp3")
        n = 2
        while os.path.exists(dest):
            dest = os.path.join(vdir, "songs", f"{base} ({n}).mp3")
            n += 1
        try:
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-vn", "-ac", "2", "-ar", "44100", "-b:a", "256k", dest],
                           capture_output=True, check=True)
            meta[os.path.basename(dest)] = {"has_music": bool(has_music), "uploaded": True}
            added += 1
        finally:
            try:
                os.remove(src)
            except Exception:
                pass
    with open(os.path.join(vdir, "songs_meta.json"), "w") as f:
        json.dump(meta, f, indent=2)
    return added


def _clips(model_id: str) -> List[str]:
    return sorted(glob.glob(os.path.join(voice_dir(model_id), "clips", "*.wav")))


def _prep(model_id: str) -> dict:
    try:
        with open(os.path.join(voice_dir(model_id), "prep.json")) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_prep(model_id: str, prep: dict):
    p = os.path.join(voice_dir(model_id), "prep.json")
    with open(p + ".tmp", "w") as f:
        json.dump(prep, f, indent=2)
    os.replace(p + ".tmp", p)


def _backup_dir(model_id: str) -> str:
    return os.path.join(voice_dir(model_id), "progress_backup")


def _step_of(path: str) -> int:
    m = re.search(r"_step_(\d+)\.pth$", path)
    return int(m.group(1)) if m else 0


def _saved_step(model_id: str) -> int:
    """Training steps already done and saved (run folder or its backup)."""
    found = glob.glob(os.path.join(_run_dir(model_id), "DiT_epoch_*_step_*.pth")) + \
        glob.glob(os.path.join(_backup_dir(model_id), "DiT_epoch_*_step_*.pth"))
    return max((_step_of(p) for p in found), default=0)


def trained(model_id: str) -> bool:
    return engines.seedvc_checkpoint(_info(model_id)) is not None


def _model_file(model_id: str) -> Optional[dict]:
    """The installed Seed-VC model: size and date, so the studio can show it is really there."""
    ck = engines.seedvc_checkpoint(_info(model_id))
    if not ck:
        return None
    try:
        st = os.stat(ck[0])
        return {"size_mb": round(st.st_size / 1e6), "saved_at": st.st_mtime}
    except Exception:
        return None


def status(model_id: str) -> dict:
    st = read_status(model_id)
    running = _JOB["voice"] == model_id
    if not running and st.get("state") in ("downloading", "preparing", "training"):
        # the server restarted (new Kaggle session) in the middle: it can continue from the backup
        st = _set(model_id, state="stopped",
                  message="Lyra restarted while training. Press Continue: it resumes from the last saved step.")
    clips = _clips(model_id)
    minutes = st.get("clip_minutes")
    return {
        **st,
        "model_id": model_id,
        "name": _info(model_id)["name"],
        "running": running,
        "trained": trained(model_id),
        "seedvc_installed": engines.seedvc_available(),
        "songs": len(songs(model_id)),
        "clips": len(clips),
        "clip_minutes": minutes,
        "saved_step": _saved_step(model_id),
        "model_file": _model_file(model_id),
        # was the last training run completed? (the plan's preset steps, in one-GPU-equivalent steps)
        "finished_steps": ((st.get("plan") or {}).get("preset_steps") or st.get("total_steps"))
        if st.get("state") == "ready" and trained(model_id) else None,
        "gpu_count": _gpu_count(),
        "log_tail": _log_tail(model_id),
    }


# ---------------------------------------------------------------------------
# songs from a YouTube playlist
# ---------------------------------------------------------------------------

def _safe_name(title: str) -> str:
    base = re.sub(r"[^\w\- ]+", "", title or "song").strip()[:90] or "song"
    return base + ".mp3"


def _playlist_entries(url: str) -> List[dict]:
    import yt_dlp
    import audio_processor
    opts = audio_processor._get_yt_dlp_opts()
    opts.update({"extract_flat": "in_playlist", "noplaylist": False, "skip_download": True, "quiet": True})
    opts.pop("postprocessors", None)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    out = []
    for e in (info or {}).get("entries") or []:
        if e and e.get("id"):
            out.append({"title": e.get("title") or e["id"], "duration": e.get("duration") or 0,
                        "url": f"https://www.youtube.com/watch?v={e['id']}"})
    return out


def _usable(entry: dict) -> Optional[str]:
    t = (entry.get("title") or "").lower()
    word = next((w for w in SKIP_WORDS if w in t), None)
    if word:
        return f"looks like a '{word.strip()}' version"
    d = entry.get("duration") or 0
    if d and d > 600:
        return "longer than 10 minutes"
    if d and d < 60:
        return "shorter than a minute"
    return None


def _download_one(entry: dict, work: str) -> str:
    """Through the user's download helper when it is running (YouTube blocks cloud servers), else here."""
    import helper_bridge
    os.makedirs(work, exist_ok=True)
    if helper_bridge.BRIDGE.is_online():
        return helper_bridge.BRIDGE.request({"kind": "url", "url": entry["url"]}, work, timeout=600)["path"]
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


def _download(model_id: str, url: str, limit: int):
    import helper_bridge
    import song_source
    vdir = voice_dir(model_id)
    entries = _playlist_entries(url)
    if not entries:
        raise RuntimeError("No videos found in that playlist (is it public?).")
    have = {s.lower() for s in songs(model_id)}
    picked, skipped = [], []
    for e in entries:
        why = _usable(e)
        name = _safe_name(e["title"])
        if why:
            skipped.append({"song": e["title"], "why": why})
        elif name.lower() in have:
            picked.append(None)                         # already downloaded: counts toward the limit
        else:
            picked.append(e)
        if len(picked) >= limit:
            break
    todo = [e for e in picked if e]
    via = "your computer (download helper)" if helper_bridge.BRIDGE.is_online() else "the server"
    _set(model_id, state="downloading", playlist_skipped=skipped[:20], download_total=len(todo), downloaded=0,
         download_errors=[], message=f"Downloading {len(todo)} songs through {via}...")
    errors, got = [], 0
    for i, e in enumerate(todo):
        if _JOB["stop"]:
            raise InterruptedError()
        _set(model_id, progress=int(100 * i / max(1, len(todo))),
             message=f"Downloading song {i + 1} of {len(todo)}: {e['title'][:60]}")
        work = os.path.join(vdir, "_incoming", f"dl_{i}")
        try:
            src = _download_one(e, work)
            dest = os.path.join(vdir, "songs", _safe_name(e["title"]))
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-vn", "-ac", "2", "-ar", "44100", "-b:a", "256k",
                            dest], capture_output=True, check=True)
            got += 1
            _set(model_id, downloaded=got)
        except Exception as ex:
            msg = str(ex)
            errors.append({"song": e["title"], "why": msg[:160]})
            _set(model_id, download_errors=errors)
            if song_source.is_bot_block(msg) and not helper_bridge.BRIDGE.is_online():
                raise RuntimeError("YouTube blocked this server's downloads. Start the download helper on your "
                                   "computer ('Download through your computer' under the song link box), then press "
                                   f"the button again. {got} songs were saved so far.")
        finally:
            shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(os.path.join(vdir, "_incoming"), ignore_errors=True)


# ---------------------------------------------------------------------------
# clean vocal clips
# ---------------------------------------------------------------------------

def _cut_clips(vocal: str, out_prefix: str) -> float:
    """Cut a clean vocal into 2-25 s clips at pauses. Returns seconds of singing kept."""
    import librosa
    y, sr = librosa.load(vocal, sr=44100, mono=True)
    if len(y) < sr * CLIP_MIN:
        return 0.0
    spans = []
    for a, b in librosa.effects.split(y, top_db=35, frame_length=2048, hop_length=512):
        if spans and a - spans[-1][1] < int(0.35 * sr) and (b - spans[-1][0]) < CLIP_MAX * sr:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    kept, k = 0.0, 0
    loud = np.sqrt(np.mean(y ** 2)) + 1e-9
    for a, b in spans:
        while b - a > CLIP_MAX * sr:                      # very long phrases are split
            spans.append([a + int(CLIP_MAX * 0.6 * sr), b])
            b = a + int(CLIP_MAX * 0.6 * sr)
        seg = y[a:b]
        if len(seg) < CLIP_MIN * sr or np.sqrt(np.mean(seg ** 2)) < loud * 0.3:
            continue
        fade = int(0.01 * sr)
        seg = seg.copy()
        seg[:fade] *= np.linspace(0, 1, fade)
        seg[-fade:] *= np.linspace(1, 0, fade)
        peak = float(np.max(np.abs(seg))) or 1.0
        sf.write(f"{out_prefix}_{k:03d}.wav", (seg / peak * 0.9).astype(np.float32), sr, subtype="PCM_16")
        kept += len(seg) / sr
        k += 1
    return kept


def _prepare(model_id: str):
    import separation
    import audio_processor
    vdir = voice_dir(model_id)
    prep = _prep(model_id)
    smeta = _songs_meta(model_id)
    names = songs(model_id)
    todo = [n for n in names if n not in prep]
    for i, name in enumerate(todo):
        if _JOB["stop"]:
            raise InterruptedError()
        _set(model_id, state="preparing", progress=int(100 * i / max(1, len(todo))),
             message=f"Cleaning vocal {i + 1} of {len(todo)}: {name[:60]}")
        work = os.path.join(vdir, "_sep", f"s{i}")
        try:
            if name in smeta:
                a_cappella = not smeta[name].get("has_music", True)
            else:
                a_cappella = any(w in name.lower() for w in ACAPPELLA_WORDS)
            sep = separation.separate_pro(os.path.join(vdir, "songs", name), work, has_music=not a_cappella,
                                          split_backing=not a_cappella, dereverb=True)
            stem = re.sub(r"[^\w]+", "_", os.path.splitext(name)[0])[:40]
            secs = _cut_clips(sep["lead_dry_path"], os.path.join(vdir, "clips", f"{len(prep):03d}_{stem}"))
            prep[name] = {"seconds": round(secs, 1)}
            _log(model_id, f"prepared {name}: {secs / 60:.1f} min of singing")
        except Exception as e:
            prep[name] = {"seconds": 0, "error": str(e)[:200]}
            _log(model_id, f"could not prepare {name}: {e}")
        finally:
            shutil.rmtree(work, ignore_errors=True)
            audio_processor.clear_memory()
        _save_prep(model_id, prep)
    shutil.rmtree(os.path.join(vdir, "_sep"), ignore_errors=True)
    minutes = round(sum(v.get("seconds", 0) for v in prep.values()) / 60, 1)
    _set(model_id, clip_minutes=minutes)
    return minutes


# ---------------------------------------------------------------------------
# training
# ---------------------------------------------------------------------------

def _gpu_count() -> int:
    try:
        import torch
        return torch.cuda.device_count() if torch.cuda.is_available() else 0
    except Exception:
        return 0


def _gpu_for_training() -> int:
    """The second GPU when there are two (Kaggle T4 x2), so songs can still be converted on the first."""
    return 1 if _gpu_count() > 1 else 0


MULTI_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "seedvc_train_multi.py")


def _plan(model_id: str, preset_steps: int, done: int, world: int) -> dict:
    """
    How many optimizer steps this run needs. On N GPUs each step learns from N times the clips,
    so the remaining work takes 1/N of the steps. Runs that switch between one and two GPUs keep
    an "equivalent one-GPU steps" count, so the preset always means the same amount of training.
    """
    old = read_status(model_id).get("plan") or {}
    if old and done >= old.get("step_base", 0):
        equiv = old.get("equiv_base", 0) + (done - old.get("step_base", 0)) * old.get("world", 1)
    else:
        equiv = done
    if old.get("world") == world and old.get("preset_steps") == preset_steps and done >= old.get("step_base", 0):
        return old
    left = max(0, preset_steps - equiv)
    plan = {"world": world, "preset_steps": preset_steps, "step_base": done, "equiv_base": equiv,
            "max_steps": done + -(-left // world)}
    _set(model_id, plan=plan)
    return plan


def _backup_latest(model_id: str):
    """Copy the newest checkpoint next to the songs (survives the end of a Kaggle session)."""
    found = glob.glob(os.path.join(_run_dir(model_id), "DiT_epoch_*_step_*.pth"))
    if not found:
        return
    newest = max(found, key=_step_of)
    bdir = _backup_dir(model_id)
    os.makedirs(bdir, exist_ok=True)
    if os.path.exists(os.path.join(bdir, os.path.basename(newest))):
        return
    tmp = os.path.join(bdir, "_copying.tmp")
    shutil.copy2(newest, tmp)
    for old in glob.glob(os.path.join(bdir, "DiT_epoch_*.pth")):
        os.remove(old)
    os.replace(tmp, os.path.join(bdir, os.path.basename(newest)))


def _restore_backup(model_id: str):
    """Put the backed-up checkpoint back into Seed-VC's run folder, so train.py resumes from it."""
    rdir = _run_dir(model_id)
    os.makedirs(rdir, exist_ok=True)
    for b in glob.glob(os.path.join(_backup_dir(model_id), "DiT_epoch_*_step_*.pth")):
        dest = os.path.join(rdir, os.path.basename(b))
        if _step_of(b) > max((_step_of(p) for p in glob.glob(os.path.join(rdir, "DiT_epoch_*.pth"))), default=0):
            shutil.copy2(b, dest)


def _train(model_id: str, steps: int, both_gpus: bool = True):
    info = _info(model_id)
    clips = _clips(model_id)
    if len(clips) < 20:
        raise RuntimeError(f"Only {len(clips)} clean clips were found: add more singing (at least 5-10 minutes; 30+ minutes works best).")
    _restore_backup(model_id)
    done = _saved_step(model_id)
    world = _gpu_count() if both_gpus and _gpu_count() > 1 else 1
    plan = _plan(model_id, int(steps), done, world)
    max_steps = plan["max_steps"]
    args = ["--config", engines.SEEDVC_SINGING_CONFIG,
            "--dataset-dir", os.path.join(voice_dir(model_id), "clips"), "--run-name", _run_name(model_id),
            "--batch-size", "2", "--max-steps", str(int(max_steps)), "--max-epochs", "1000",
            "--save-every", str(SAVE_EVERY), "--num-workers", "0"]
    if world > 1:
        cmd = [engines._python(), "-m", "torch.distributed.run", "--nproc_per_node", str(world),
               "--master_port", "29531", MULTI_SCRIPT] + args
    else:
        cmd = [engines._python(), "train.py"] + args + ["--gpu", str(_gpu_for_training())]

    def equiv(step: int) -> int:
        return plan["equiv_base"] + (step - plan["step_base"]) * plan["world"]

    _set(model_id, state="training", step=done, total_steps=int(max_steps), gpus=world,
         progress=int(100 * min(1.0, equiv(done) / steps)),
         message=(f"Resuming training from step {done} on {world} GPU{'s' if world > 1 else ''}..." if done
                  else f"Starting training on {world} GPU{'s' if world > 1 else ''} (downloads the base model once)..."))
    _log(model_id, f"$ {' '.join(cmd)}")
    env = dict(os.environ, PYTHONUNBUFFERED="1", MPLBACKEND="Agg")
    proc = subprocess.Popen(cmd, cwd=engines.SEEDVC_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, bufsize=1, env=env, start_new_session=True)
    _JOB["proc"] = proc
    t0, step0 = time.time(), done
    last_lines = []
    for raw in proc.stdout:
        for line in raw.replace("\r", "\n").split("\n"):
            line = line.strip()
            if not line:
                continue
            m = re.search(r"epoch (\d+), step (\d+), loss: ([\d.]+)", line)
            if m:
                step = int(m.group(2))
                rate = (step - step0) / max(1e-6, time.time() - t0)
                left = (max_steps - step) / rate if rate > 0 and step > step0 else None
                _set(model_id, step=step, progress=int(100 * min(1.0, equiv(step) / steps)), loss=round(float(m.group(3)), 4),
                     eta_s=int(left) if left else None,
                     message=f"Training: step {step} of {max_steps}" + (f" on {world} GPUs" if world > 1 else "")
                     + (f" · about {_fmt(left)} left" if left else ""))
                if step % 100 == 0:
                    _log(model_id, line)
                continue
            if "it/s" in line or "s/it" in line:          # tqdm bars
                continue
            _log(model_id, line)
            last_lines = (last_lines + [line])[-30:]
            if line.startswith("Saving..") or "Final model saved" in line:
                threading.Thread(target=_backup_quietly, args=(model_id,), daemon=True).start()
    proc.wait()
    _JOB["proc"] = None
    if _JOB["stop"]:
        _backup_quietly(model_id)
        raise InterruptedError()
    final = os.path.join(_run_dir(model_id), "ft_model.pth")
    if proc.returncode != 0 or not os.path.exists(final):
        _backup_quietly(model_id)
        if world > 1 and _saved_step(model_id) <= done:
            # two-GPU training could not start or failed before saving anything new: carry on with one GPU
            _log(model_id, "Two-GPU training failed (see the lines above); continuing on one GPU from the same step.")
            _set(model_id, message="Two-GPU training failed; continuing on one GPU from the same step...")
            return _train(model_id, steps, both_gpus=False)
        raise RuntimeError("Seed-VC training stopped with an error. " + " | ".join(last_lines[-4:])[:500])
    _install(model_id, info)


def _backup_quietly(model_id: str):
    try:
        time.sleep(3)                                     # let torch.save finish writing
        _backup_latest(model_id)
    except Exception as e:
        _log(model_id, f"backup of the checkpoint failed: {e}")


def _install(model_id: str, info: dict):
    """Move the finished model where the Seed-VC engine finds it, and make a voice sample from the clips."""
    dest = os.path.join(info["dir"], "seedvc")
    os.makedirs(dest, exist_ok=True)
    shutil.move(os.path.join(_run_dir(model_id), "ft_model.pth"), os.path.join(dest, "ft_model.pth"))
    for old in glob.glob(os.path.join(dest, "*.yml")):
        os.remove(old)
    for cfg in glob.glob(os.path.join(_run_dir(model_id), "*.yml")):
        shutil.copy(cfg, dest)
    if _clips(model_id):
        # the cleanest phrases (dry, steady, least echo) across all clips make the sample Seed-VC listens to
        engines.best_reference_from_clips(info)
    _set(model_id, installed_steps=_saved_step(model_id), installed_at=time.time())
    shutil.rmtree(_backup_dir(model_id), ignore_errors=True)
    shutil.rmtree(_run_dir(model_id), ignore_errors=True)


def _fmt(seconds: float) -> str:
    seconds = int(seconds)
    h, m = seconds // 3600, (seconds % 3600) // 60
    return f"{h} h {m} min" if h else f"{max(1, m)} min"


# ---------------------------------------------------------------------------
# entry points
# ---------------------------------------------------------------------------

def start(model_id: str, playlist_url: Optional[str] = None, limit: int = DEFAULT_SONGS,
          preset: str = "best", restart: bool = False, both_gpus: bool = True) -> dict:
    """Download (optional), prepare and train in one go, in the background."""
    if not engines.seedvc_available():
        raise RuntimeError("Seed-VC is not installed yet. Start Lyra with Seed-VC switched on and wait until it is ready.")
    steps = STEP_PRESETS.get(preset, STEP_PRESETS["best"])
    with _LOCK:
        if _JOB["voice"]:
            raise RuntimeError("A voice is already training. Wait for it, or stop it first.")
        _JOB.update(voice=model_id, proc=None, stop=False)
    if restart:
        shutil.rmtree(_run_dir(model_id), ignore_errors=True)
        shutil.rmtree(_backup_dir(model_id), ignore_errors=True)
        _set(model_id, plan=None)
    _set(model_id, state="downloading" if playlist_url else "preparing", progress=0, preset=preset, total_steps=steps,
         message="Reading the playlist..." if playlist_url else "Starting...", started_at=time.time(), error=None)
    _set(model_id, both_gpus=bool(both_gpus))
    threading.Thread(target=_work, args=(model_id, playlist_url, int(limit), steps, bool(both_gpus)), daemon=True).start()
    return status(model_id)


def _work(model_id: str, url: Optional[str], limit: int, steps: int, both_gpus: bool = True):
    try:
        if url:
            _download(model_id, url, limit)
        if not songs(model_id):
            raise RuntimeError("Add some singing first: upload recordings or a playlist.")
        minutes = _prepare(model_id)
        _log(model_id, f"{minutes} minutes of clean singing in {len(_clips(model_id))} clips")
        _train(model_id, steps, both_gpus)
        _set(model_id, state="ready", progress=100, eta_s=None,
             message=f"Done. Seed-VC now sings as {_info(model_id)['name']} (trained on {minutes} min of singing).")
    except InterruptedError:
        _set(model_id, state="stopped", eta_s=None,
             message="Stopped. Songs, clean clips and the last saved training step are kept: press Continue.")
    except Exception as e:
        logger.error(f"Seed-VC voice training failed: {e}", exc_info=True)
        _set(model_id, state="error", eta_s=None, message=str(e)[:600])
    finally:
        _JOB.update(voice=None, proc=None, stop=False)


def stop(model_id: str) -> bool:
    if _JOB["voice"] != model_id:
        return False
    _JOB["stop"] = True
    proc = _JOB.get("proc")
    if proc and proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except Exception:
            proc.terminate()
    return True
