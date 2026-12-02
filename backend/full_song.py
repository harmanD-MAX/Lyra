"""
"Make full song": a converted song, sung again as a new full song, always in Arijit Singh's voice.

    1. ACE-Step 1.5 (cover mode) writes a new full song from the converted song:
       same lyrics, melody and music style, new arrangement and a natural voice
    2. Lyra separates that song into vocal and music (RoFormer chain)
    3. the vocal is re-sung as Arijit Singh (Seed-VC / RVC, Lyra's voice engines)
    4. Arijit's vocal and ACE-Step's music are mixed and mastered (Lyra's chain)

ACE-Step runs as a separate process in its own environment (tools/setup_acestep.sh,
installed automatically on first use; see tools/acestep_runner.py). One full song
is made at a time. Each run lives in <job>/full_songs/<run id>/ with a status.json.
"""

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from typing import Callable, Optional

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ACESTEP_DIR = os.environ.get("LYRA_ACESTEP_DIR", os.path.join(BASE_DIR, "third_party", "ACE-Step-1.5"))
ACESTEP_MODEL = os.environ.get("LYRA_ACESTEP_MODEL", "acestep-v15-turbo")
VOICE_MODEL = "arijit_singh"            # the full song is always sung by Arijit Singh
RUN_ID_RE = re.compile(r"^[a-f0-9]{10}$")
MEDIA = {"master_mp3": "master_remastered.mp3", "master_wav": "master_remastered.wav",
         "clean_mp3": "master_clean.mp3", "ai_voice": "ace/song.wav"}

_LOCK = threading.Lock()
_BUSY = {"run": None}


# ---------------------------------------------------------------------------
# install
# ---------------------------------------------------------------------------

def _venv_python() -> str:
    return os.path.join(ACESTEP_DIR, ".venv", "bin", "python")


def installed() -> bool:
    return os.path.exists(_venv_python()) and os.path.exists(os.path.join(ACESTEP_DIR, ".lyra_ready"))


def _stream(cmd, on_line: Callable[[str], None], cwd: Optional[str] = None) -> tuple:
    """Run a command, feeding each output line to on_line. Returns (exit code, last lines)."""
    env = dict(os.environ)
    env["PATH"] = os.path.expanduser("~/.local/bin") + os.pathsep + env.get("PATH", "")
    env["MPLBACKEND"] = "Agg"  # Jupyter/Kaggle set an inline backend these environments lack
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    tail = []
    for line in proc.stdout:
        line = line.rstrip()
        tail = (tail + [line])[-40:]
        on_line(line)
    return proc.wait(), "\n".join(tail)


def _progress_lines(set_status, lo: int, hi: int) -> Callable[[str], None]:
    """Map "LYRA_PROGRESS pct msg" lines (0..100 of a step) onto lo..hi of the whole run."""
    def on_line(line: str):
        m = re.match(r"^LYRA_PROGRESS (\d+) (.*)$", line)
        if m:
            pct = lo + (hi - lo) * min(100, int(m.group(1))) / 100.0
            set_status(progress=int(pct), message=m.group(2))
    return on_line


def _uv() -> Optional[str]:
    for cand in (shutil.which("uv"), os.path.expanduser("~/.local/bin/uv"), os.path.expanduser("~/.cargo/bin/uv")):
        if cand and os.path.exists(cand):
            return cand
    return None


def _ensure_extras(set_status):
    """Whisper (lyrics) must be importable in ACE-Step's Python; put it back if a sync removed it."""
    ok = subprocess.run([_venv_python(), "-c", "import whisper, soundfile"], capture_output=True).returncode == 0
    if ok:
        return
    set_status(message="Adding the lyrics reader (Whisper) to the song engine...")
    uv = _uv()
    if uv:
        cmd = [uv, "pip", "install", "--python", _venv_python(), "openai-whisper", "soundfile"]
    else:  # uv-made environments have no pip until ensurepip runs
        subprocess.run([_venv_python(), "-m", "ensurepip", "--upgrade"], capture_output=True)
        cmd = [_venv_python(), "-m", "pip", "install", "openai-whisper", "soundfile"]
    rc, tail = _stream(cmd, lambda line: None)
    if rc != 0 or subprocess.run([_venv_python(), "-c", "import whisper"], capture_output=True).returncode != 0:
        raise RuntimeError("Could not install Whisper for reading lyrics: " + tail[-400:])


def ensure_installed(set_status):
    if installed():
        _ensure_extras(set_status)
        return
    set_status(progress=1, message="Installing the song engine (first time only, about 5-10 minutes)...")
    script = os.path.join(BASE_DIR, "tools", "setup_acestep.sh")
    env_dir = {"LYRA_ACESTEP_DIR": ACESTEP_DIR}
    os.environ.update(env_dir)
    rc, tail = _stream(["bash", script], _progress_lines(set_status, 0, 100))
    if rc != 0 or not installed():
        raise RuntimeError("Could not install ACE-Step: " + tail[-600:])
    _ensure_extras(set_status)


# ---------------------------------------------------------------------------
# runs
# ---------------------------------------------------------------------------

def runs_dir(job_dir: str) -> str:
    return os.path.join(job_dir, "full_songs")


def run_dir(job_dir: str, run_id: str) -> str:
    if not RUN_ID_RE.match(run_id or ""):
        raise ValueError("Invalid run id")
    return os.path.join(runs_dir(job_dir), run_id)


def read_status(rdir: str) -> dict:
    try:
        with open(os.path.join(rdir, "status.json")) as f:
            return json.load(f)
    except Exception:
        return {}


def _writer(rdir: str):
    lock = threading.Lock()

    def set_status(**changes):
        with lock:
            st = read_status(rdir)
            st.update(changes)
            st["updated_at"] = time.time()
            tmp = os.path.join(rdir, "status.json.tmp")
            with open(tmp, "w") as f:
                json.dump(st, f, indent=2)
            os.replace(tmp, os.path.join(rdir, "status.json"))
    return set_status


def list_runs(job_dir: str) -> list:
    d = runs_dir(job_dir)
    if not os.path.isdir(d):
        return []
    out = [read_status(os.path.join(d, r)) for r in os.listdir(d) if RUN_ID_RE.match(r)]
    return sorted([s for s in out if s], key=lambda s: -s.get("created_at", 0))


def _job_inputs(job_dir: str) -> dict:
    """The converted song, the vocal to read lyrics from, the engine used, and a style caption."""
    def first(*names):
        return next((os.path.join(job_dir, n) for n in names if os.path.exists(os.path.join(job_dir, n))), None)
    source = first("master_clean.wav", "master_remastered.wav")
    if not source:
        raise RuntimeError("The converted song isn't on the server anymore.")
    lyrics_from = first("vocals_lead_dry.wav", "vocals_lead.wav", "vocals.wav", "converted_vocals.wav")
    state, analysis = {}, {}
    for name, target in (("pipeline_state.json", state), ("analysis.json", analysis)):
        try:
            with open(os.path.join(job_dir, name)) as f:
                target.update(json.load(f))
        except Exception:
            pass
    return {"source": source, "lyrics_from": lyrics_from,
            "engine": (state.get("params") or {}).get("engine", "auto"), "analysis": analysis}


def default_caption(job_dir: str) -> str:
    try:
        a = _job_inputs(job_dir)["analysis"]
    except Exception:
        a = {}
    bits = ["Bollywood Hindi song", "soulful emotional male vocals"]
    if a.get("bpm"):
        bits.append(f"{round(float(a['bpm']))} BPM")
    if a.get("key") or a.get("detected_key"):
        bits.append(str(a.get("key") or a.get("detected_key")))
    bits.append("rich arrangement, studio quality")
    return ", ".join(bits)


def generate_with_ace(source: str, lyrics_from: Optional[str], lyrics: str, caption: str, strength: float,
                      out_dir: str, set_status, lo: int = 0, hi: int = 70, lora: Optional[str] = None) -> dict:
    """
    Run ACE-Step 1.5 cover mode on `source`. Returns {"path", "lyrics", "language"}.
    With `lora`, ACE-Step sings in that trained voice itself (no conversion needed).
    """
    import ace_voice
    import audio_processor
    if ace_voice._TRAINING.get("voice"):
        raise RuntimeError("The GPU is busy training a voice. Try again when training finishes.")
    ensure_installed(set_status)
    audio_processor.unload_vc_cache()  # ACE-Step needs the GPU memory
    audio_processor.clear_memory()
    os.makedirs(out_dir, exist_ok=True)
    req = {"acestep_dir": ACESTEP_DIR, "source": source, "lyrics_from": lyrics_from, "lyrics": lyrics or "",
           "language": "hi", "caption": caption, "strength": strength, "duration": 0, "model": ACESTEP_MODEL,
           "seed": int(time.time()) % 100000, "out_dir": out_dir, "lora_path": lora or "", "lora_scale": 1.0}
    req_path = os.path.join(out_dir, "request.json")
    with open(req_path, "w") as f:
        json.dump(req, f)
    set_status(progress=lo + 2, message="Starting the song engine...")
    rc, tail = _stream([_venv_python(), os.path.join(BASE_DIR, "tools", "acestep_runner.py"), req_path],
                       _progress_lines(set_status, lo, hi), cwd=ACESTEP_DIR)
    try:
        with open(os.path.join(out_dir, "result.json")) as f:
            res = json.load(f)
    except Exception:
        res = {"ok": False, "error": tail[-600:]}
    if not res.get("ok"):
        err = RuntimeError(res.get("error") or "The song engine failed")
        err.lyrics = res.get("lyrics")
        raise err
    return res


def master_direct(song_wav: str, out_dir: str) -> dict:
    """Light master for ACE-Step output: 44.1 kHz, streaming loudness. No EQ, no conversion."""
    import librosa
    import numpy as np
    import soundfile as sf
    import audio_processor
    y, sr = sf.read(song_wav, dtype="float32", always_2d=True)
    if sr != 44100:
        y = librosa.resample(y.T, orig_sr=sr, target_sr=44100).T
        sr = 44100
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    y = audio_processor.master_for_streaming(y[:, :2], sr)
    out = {}
    for name in ("master_remastered", "master_clean"):
        wav = os.path.join(out_dir, f"{name}.wav")
        sf.write(wav, y, sr, subtype="PCM_24")
        mp3 = os.path.join(out_dir, f"{name}.mp3")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav, "-codec:a", "libmp3lame", "-q:a", "2", mp3],
                       capture_output=True)
        out[name] = wav
    return {"master_wav": out["master_remastered"], "master_mp3": os.path.join(out_dir, "master_remastered.mp3"),
            "master_clean_wav": out["master_clean"], "master_clean_mp3": os.path.join(out_dir, "master_clean.mp3")}


def start(job_dir: str, lyrics: str = "", caption: str = "", strength: float = 0.7, mode: str = "auto") -> dict:
    """Start a full song in the background. Returns its first status."""
    with _LOCK:
        if _BUSY["run"]:
            raise RuntimeError("A full song is already being made. Wait for it to finish.")
        inputs = _job_inputs(job_dir)
        run_id = uuid.uuid4().hex[:10]
        rdir = run_dir(job_dir, run_id)
        os.makedirs(rdir, exist_ok=True)
        set_status = _writer(rdir)
        import ace_voice
        direct = mode != "convert" and bool(ace_voice.lora_path("arijit"))
        set_status(id=run_id, status="running", progress=0, message="Starting...", created_at=time.time(),
                   mode="direct" if direct else "convert",
                   voice="Arijit Singh", caption=(caption or default_caption(job_dir))[:512],
                   strength=max(0.1, min(1.0, float(strength))), lyrics=(lyrics or "").strip()[:4096])
        _BUSY["run"] = run_id
    threading.Thread(target=_run, args=(job_dir, rdir, inputs, set_status), daemon=True).start()
    return read_status(rdir)


def _run(job_dir: str, rdir: str, inputs: dict, set_status):
    import audio_processor
    import engines
    import resources
    import separation
    import studio_pipeline
    try:
        st = read_status(rdir)

        # 1. ACE-Step: the new full song (in Arijit's trained voice when there is one)
        import ace_voice
        direct = st.get("mode") == "direct" and bool(ace_voice.lora_path("arijit"))
        caption = ace_voice.caption_for("arijit", st["caption"]) if direct else st["caption"]
        try:
            res = generate_with_ace(inputs["source"], inputs["lyrics_from"], st.get("lyrics") or "", caption,
                                    st["strength"], os.path.join(rdir, "ace"), set_status, 0, 85 if direct else 70,
                                    lora=ace_voice.lora_path("arijit") if direct else None)
        except RuntimeError as e:
            if getattr(e, "lyrics", None):
                set_status(lyrics=e.lyrics)
            raise
        if res.get("lyrics"):
            set_status(lyrics=res["lyrics"])
        song = res["path"]

        if direct:
            # ACE-Step already sings as Arijit: no separation, no conversion, just a light master
            set_status(progress=92, message="Mastering...")
            master_direct(song, rdir)
            set_status(status="done", progress=100, message="Your full song is ready", finished_at=time.time(),
                       engine="ACE-Step · Arijit voice", language=res.get("language"))
            return

        # 2. separate ACE-Step's song into vocal and music
        set_status(progress=72, message="Separating the new song's vocal and music...")
        sep = separation.separate_pro(song, os.path.join(rdir, "sep"), has_music=True, split_backing=False,
                                      dereverb=not resources.LITE,
                                      progress_cb=lambda p, m: set_status(message=m))
        vocal = sep["lead_dry_path"]
        music = sep["accompaniment_path"] or sep["instrumental_path"]
        audio_processor.clear_memory()

        # 3. Arijit Singh sings the vocal
        set_status(progress=82, message="Arijit Singh is singing it...")
        model_info = audio_processor.resolve_model_info(VOICE_MODEL)
        p = studio_pipeline.JobParams(model_name=VOICE_MODEL, engine=inputs.get("engine") or "auto",
                                      pitch_mode="off", autotune=False)
        engine, _ = engines.choose_engine(model_info, p.engine)
        r = studio_pipeline._render(vocal, "arijit_vocals.wav", rdir, p, model_info, engine,
                                    None, None, 0.0, None, progress=lambda pct, m: set_status(message=m))
        audio_processor.unload_vc_cache()
        audio_processor.clear_memory()

        # 4. mix and master
        set_status(progress=92, message="Mixing and mastering...")
        audio_processor.master_and_remaster_track(
            vocal_wav=r["path"], inst_wav=music, output_dir=rdir, raw_vocal_wav=vocal,
            vocal_gain_db=1.0, inst_gain_db=-1.0, reverb_amount=0.04, echo_amount=0.0, apply_autotune=False)
        for tmp in ("sep",):
            shutil.rmtree(os.path.join(rdir, tmp), ignore_errors=True)
        set_status(status="done", progress=100, message="Your full song is ready", finished_at=time.time(),
                   engine=engines.ENGINE_LABELS.get(r.get("engine") or engine, engine), language=res.get("language"))
    except Exception as e:
        logger.error(f"Full song failed: {e}", exc_info=True)
        set_status(status="error", message=str(e)[:600])
    finally:
        _BUSY["run"] = None
