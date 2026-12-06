"""
Voice engines.

    rvc     RVC v2 (40k / 48k) - Lyra's built-in engine. Needs a trained model
            (.pth + .index). Best pitch accuracy and audio cleanliness.
    seedvc  Seed-VC singing (DiT + Whisper + BigVGAN, 44.1 kHz, F0-conditioned).
            Zero-shot from a ~15s reference clip of the target voice, or a
            fine-tuned checkpoint. Clearer lyrics and closer likeness in
            Seed-VC's published singing evaluation against RVCv2-48k.

Which engine renders a job:
    1. the engine the user asked for, if it is available for that voice;
    2. otherwise ("auto") the winner recorded by tools/benchmark.py for that
       voice (models/engine_choice.json);
    3. otherwise Seed-VC when it is installed and the voice has a reference
       clip, else RVC.

Seed-VC is GPL-3.0 and is not vendored: tools/setup_seedvc.sh clones it into
backend/third_party/seed-vc (or point LYRA_SEEDVC_DIR at a checkout). It is
run as a separate process.
"""

import glob
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from typing import Callable, List, Optional

import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SEEDVC_DIR = os.environ.get("LYRA_SEEDVC_DIR", os.path.join(BASE_DIR, "third_party", "seed-vc"))
SEEDVC_SINGING_CONFIG = "configs/presets/config_dit_mel_seed_uvit_whisper_base_f0_44k.yml"
ENGINE_CHOICE_PATH = os.path.join(BASE_DIR, "models", "engine_choice.json")
REFERENCE_NAME = "reference.wav"
REFERENCE_SECONDS = 15.0  # Seed-VC fits reference + source in 30 s; 15 s leaves whole phrases room

ENGINE_LABELS = {
    "rvc": "RVC v2",
    "seedvc": "Seed-VC singing (44.1 kHz)",
    "world": "Your voice (WORLD re-synthesis)",
}


# ---------------------------------------------------------------------------
# Availability & choice
# ---------------------------------------------------------------------------

def seedvc_available() -> bool:
    """Installed and ready: an install still running in the background does not count yet."""
    if not os.path.exists(os.path.join(SEEDVC_DIR, "inference.py")):
        return False
    # setups made by setup_seedvc.sh leave a marker; older in-place installs have none
    return os.path.exists(os.path.join(SEEDVC_DIR, ".lyra_ready")) or not os.path.exists(os.path.join(SEEDVC_DIR, ".venv"))


def reference_path(model_info: dict) -> str:
    return os.path.join(model_info["dir"], REFERENCE_NAME)


def has_reference(model_info: dict) -> bool:
    p = reference_path(model_info)
    return os.path.exists(p) and os.path.getsize(p) > 10_000


def seedvc_checkpoint(model_info: dict) -> Optional[tuple]:
    """(checkpoint, config) of a Seed-VC fine-tune for this voice, if any."""
    ckpt = os.path.join(model_info["dir"], "seedvc", "ft_model.pth")
    cfgs = glob.glob(os.path.join(model_info["dir"], "seedvc", "*.yml"))
    if os.path.exists(ckpt) and cfgs:
        return ckpt, cfgs[0]
    return None


def rvc_available(model_info: dict) -> bool:
    return os.path.exists(os.path.join(model_info["dir"], model_info["pth"]))


def read_engine_choices() -> dict:
    try:
        with open(ENGINE_CHOICE_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def write_engine_choice(voice_id: str, engine: str, scores: dict):
    os.makedirs(os.path.dirname(ENGINE_CHOICE_PATH), exist_ok=True)
    data = read_engine_choices()
    data[voice_id] = {"engine": engine, "scores": scores}
    with open(ENGINE_CHOICE_PATH, "w") as f:
        json.dump(data, f, indent=2)


def engine_options(model_info: dict) -> dict:
    """What can render this voice right now."""
    return {
        "rvc": rvc_available(model_info),
        "seedvc": seedvc_available() and (has_reference(model_info) or seedvc_checkpoint(model_info) is not None),
    }


def choose_engine(model_info: dict, requested: str = "auto") -> tuple:
    """Returns (engine, reason)."""
    opts = engine_options(model_info)
    if requested in opts and opts[requested]:
        return requested, "chosen in settings"
    if model_info.get("rvc_titan") and opts["rvc"]:
        return "rvc", "TITAN RVC model trained for this voice"
    bench = read_engine_choices().get(model_info["id"])
    if bench and opts.get(bench["engine"]):
        return bench["engine"], "benchmark winner for this voice"
    if opts["rvc"]:
        return "rvc", "trained RVC model available"
    if opts["seedvc"]:
        return "seedvc", "Seed-VC reference available"
    return "rvc", "no engine ready; formant fallback"


# ---------------------------------------------------------------------------
# Reference clips
# ---------------------------------------------------------------------------

REFERENCE_MIN_PHRASE = 1.5    # seconds
REFERENCE_MAX_PHRASE = 8.0


def _split_long_phrase(seg: np.ndarray, sr: int, max_len: float = REFERENCE_MAX_PHRASE) -> List[np.ndarray]:
    """Cut a long phrase at its quietest moments (never mid-word on a hard length limit)."""
    out = [seg]
    while len(out[-1]) > max_len * sr:
        cur = out.pop()
        lo, hi = int(sr * REFERENCE_MIN_PHRASE), min(len(cur) - int(sr * REFERENCE_MIN_PHRASE), int(sr * max_len))
        if hi <= lo:
            out.append(cur[: int(sr * max_len)])
            break
        win = int(sr * 0.05)
        energy = np.convolve(cur[lo:hi] ** 2, np.ones(win) / win, mode="same")
        cut = lo + int(np.argmin(energy))
        out += [cur[:cut], cur[cut:]]
    return out


def _phrase_score(seg: np.ndarray, sr: int) -> Optional[dict]:
    """How good a phrase is as a voice sample: clean, tonal, steady pitch. None = unusable."""
    import librosa
    if np.mean(np.abs(seg) > 0.985) > 0.0005:
        return None  # clipped / distorted
    rms_db = 20.0 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)
    flatness = float(np.mean(librosa.feature.spectral_flatness(y=seg, n_fft=2048, hop_length=512)))
    try:
        f0 = librosa.yin(seg, fmin=70, fmax=1000, sr=sr, frame_length=2048, hop_length=512)
        midi = 69 + 12 * np.log2(f0 / 440.0)
        jitter = float(np.median(np.abs(np.diff(midi))))
    except Exception:
        jitter = 1.0
    return {"rms_db": rms_db, "flatness": flatness, "jitter": jitter}


def build_reference(audio_paths: List[str], out_path: str, seconds: float = REFERENCE_SECONDS) -> Optional[str]:
    """
    Make a clean ~15s reference of a voice for Seed-VC from its recordings.

    The best phrases are steady, clearly sung ones at a comfortable level, not
    the loudest: belted or clipped phrases teach Seed-VC a strained, rough
    version of the voice. Long phrases are cut at pauses, never mid-word.
    """
    import librosa
    sr = 44100
    phrases = []
    for p in audio_paths:
        try:
            y, _ = librosa.load(p, sr=sr, mono=True)
        except Exception:
            continue
        for s, e in librosa.effects.split(y, top_db=35):
            # echo / leftover music: how much sound hangs on right after the phrase ends
            tail = y[e: e + int(sr * 0.3)]
            body_db = 20.0 * np.log10(np.sqrt(np.mean(y[s:e] ** 2)) + 1e-9)
            tail_db = (20.0 * np.log10(np.sqrt(np.mean(tail ** 2)) + 1e-9) - body_db) if len(tail) > sr * 0.1 else -60.0
            for seg in _split_long_phrase(y[s:e], sr):
                if len(seg) < sr * REFERENCE_MIN_PHRASE:
                    continue
                score = _phrase_score(seg, sr)
                if score is not None:
                    score["tail_db"] = tail_db
                    phrases.append((score, seg))
    if not phrases:
        return None

    # Rank: tonal (low flatness), steady (low jitter), loudness close to the voice's typical level
    typical = float(np.median([sc["rms_db"] for sc, _ in phrases]))
    def rank(item):
        sc, _ = item
        return (abs(sc["rms_db"] - typical) / 6.0
                + sc["flatness"] * 20.0
                + min(sc["jitter"], 2.0) * 2.0
                + max(0.0, sc.get("tail_db", -60.0) + 45.0) / 5.0)   # echoey / music-bleed phrases rank lower
    phrases.sort(key=rank)

    out, total = [], 0
    gap = np.zeros(int(sr * 0.15), dtype=np.float32)
    fade = int(sr * 0.01)
    ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
    for _, seg in phrases:
        seg = seg.astype(np.float32).copy()
        # level each phrase to the typical loudness so the sample is even
        seg *= 10.0 ** ((typical - 20.0 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)) / 20.0)
        seg[:fade] *= ramp
        seg[-fade:] *= ramp[::-1]
        out += [seg, gap]
        total += len(seg)
        if total >= sr * seconds:
            break
    ref = np.concatenate(out)[: int(sr * (seconds + 1))]
    ref = ref / (np.max(np.abs(ref)) + 1e-9) * 0.9
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    sf.write(out_path, ref.astype(np.float32), sr, subtype="PCM_24")
    return out_path


REFERENCE_MARK = ".reference_v2"     # sample picked with the echo-aware ranking (or chosen by the user)


def _mark_reference(model_info: dict):
    try:
        open(os.path.join(model_info["dir"], REFERENCE_MARK), "w").close()
    except Exception:
        pass


def best_reference_from_clips(model_info: dict, max_clips: int = 40) -> Optional[str]:
    """Pick the cleanest sample (dry, steady, least echo) from all of a voice's Seed-VC training clips."""
    clips = sorted(glob.glob(os.path.join(model_info["dir"], "seedvc_training", "clips", "*.wav")))
    if not clips:
        return None
    if len(clips) > max_clips:                       # spread over the whole set, not just the first songs
        step = len(clips) / float(max_clips)
        clips = [clips[int(i * step)] for i in range(max_clips)]
    out = build_reference(clips, reference_path(model_info))
    if out:
        _mark_reference(model_info)
    return out


def refresh_reference(model_info: dict):
    """Once per voice: replace an older auto-made sample with the echo-aware pick."""
    if os.path.exists(os.path.join(model_info["dir"], REFERENCE_MARK)):
        return
    try:
        if best_reference_from_clips(model_info):
            logger.info(f"Seed-VC sample for {model_info.get('name')} re-picked from its training clips")
        else:
            _mark_reference(model_info)              # no clips to pick from: keep the current sample
    except Exception as e:
        logger.warning(f"Could not re-pick the Seed-VC sample: {e}")


def save_reference_upload(src_path: str, model_info: dict) -> str:
    """Use an uploaded dry clip of the target voice as its Seed-VC reference."""
    out = build_reference([src_path], reference_path(model_info))
    _mark_reference(model_info)                      # the user's choice: never replace it automatically
    return out


# ---------------------------------------------------------------------------
# Seed-VC inference / fine-tuning (separate process)
# ---------------------------------------------------------------------------

def _python() -> str:
    """Seed-VC's own Python (its private environment), or Lyra's when it was installed in place."""
    if os.environ.get("LYRA_SEEDVC_PYTHON"):
        return os.environ["LYRA_SEEDVC_PYTHON"]
    venv = os.path.join(SEEDVC_DIR, ".venv", "bin", "python")
    return venv if os.path.exists(venv) else sys.executable


GUIDED_SCRIPT = os.path.join(BASE_DIR, "tools", "seedvc_guided.py")


SEEDVC_STEPS = 30          # Seed-VC's recommended range for singing is 30-50; 30 is ~25% faster than 40


def _gpu_ids() -> List[str]:
    """CUDA devices this process may use, as strings ('0', '1')."""
    vis = os.environ.get("CUDA_VISIBLE_DEVICES")
    if vis is not None:
        return [d.strip() for d in vis.split(",") if d.strip() and d.strip() != "-1"]
    try:
        import torch
        return [str(i) for i in range(torch.cuda.device_count())]
    except Exception:
        return []


def convert_seedvc(source_wav: str, model_info: dict, out_wav: str, semitones: int = 0,
                   diffusion_steps: int = SEEDVC_STEPS, f0_curve: Optional[np.ndarray] = None, f0_fps: float = 100.0,
                   progress_cb: Optional[Callable] = None) -> str:
    """
    Render `source_wav` in the target voice with Seed-VC.

    f0_curve: Lyra's cleaned (and optionally corrected) melody for the source, in Hz
    with 0 for unvoiced frames, at `f0_fps`. When given, Seed-VC sings this curve
    instead of re-reading the pitch from the audio (see tools/seedvc_guided.py).
    """
    if not seedvc_available():
        raise RuntimeError("Seed-VC is not installed (run backend/tools/setup_seedvc.sh)")
    reference = reference_path(model_info)
    refresh_reference(model_info)
    if not has_reference(model_info):
        raise RuntimeError(f"No reference clip for {model_info['name']}")
    work = tempfile.mkdtemp(prefix="lyra_seedvc_")
    reference = _fit_reference(reference, os.path.join(work, "reference_fit.wav"))
    args = [
        "--source", os.path.abspath(source_wav),
        "--target", os.path.abspath(reference),
        "--output", work,
        "--diffusion-steps", str(int(diffusion_steps)),
        "--f0-condition", "True",
        "--auto-f0-adjust", "False",
        "--semi-tone-shift", str(int(semitones)),
        "--inference-cfg-rate", "0.7",
        "--fp16", "True",
    ]
    ft = seedvc_checkpoint(model_info)
    if ft:
        args += ["--checkpoint", os.path.abspath(ft[0]), "--config", os.path.abspath(ft[1])]
    gpus = _gpu_ids()
    try:
        seconds = sf.info(source_wav).duration
    except Exception:
        seconds = 0.0
    split = len(gpus) >= 2 and seconds >= 40.0       # short clips are not worth loading the model twice
    if progress_cb:
        progress_cb(72, f"Seed-VC singing ({diffusion_steps} steps), phrase by phrase"
                        f"{' on both GPUs' if split else ''}, for {model_info['name']}...")

    def outputs():
        return sorted(glob.glob(os.path.join(work, "vc_*.wav")), key=os.path.getmtime)

    # Phrase-by-phrase render (cuts only in pauses) with Lyra's pitch curve, if given
    proc = None
    if os.path.exists(GUIDED_SCRIPT):
        cmd = [_python(), GUIDED_SCRIPT]
        if f0_curve is not None:
            curve_path = os.path.join(work, "lyra_f0.npy")
            np.save(curve_path, np.asarray(f0_curve, dtype=np.float32))
            cmd += ["--lyra-f0", curve_path, "--lyra-f0-fps", str(float(f0_fps))]
        if split:
            proc = _run_split(cmd, args, gpus[:2], work)
        if proc is None or proc.returncode != 0:
            for f in outputs():
                os.remove(f)
            proc = subprocess.run(cmd + args, cwd=SEEDVC_DIR, capture_output=True, text=True)
        guided_ok = f0_curve is None or "[lyra] using Lyra's cleaned pitch curve" in proc.stdout
        if proc.returncode != 0 or not outputs() or not guided_ok:
            logger.warning(f"Seed-VC phrase render failed; using Seed-VC's own inference: "
                           f"{(proc.stderr or proc.stdout)[-800:]}")
            for f in outputs():
                os.remove(f)
            proc = None
    if proc is None:
        proc = subprocess.run([_python(), "inference.py"] + args, cwd=SEEDVC_DIR, capture_output=True, text=True)
    if proc.returncode != 0:
        shutil.rmtree(work, ignore_errors=True)
        raise RuntimeError(f"Seed-VC failed: {proc.stderr[-1500:]}")
    outs = outputs()
    if not outs:
        shutil.rmtree(work, ignore_errors=True)
        raise RuntimeError("Seed-VC produced no output")
    y, sr = sf.read(outs[-1], always_2d=True)
    sf.write(out_wav, y, sr, subtype="PCM_24")
    shutil.rmtree(work, ignore_errors=True)
    return out_wav


def _run_split(cmd: list, args: list, gpus: List[str], work: str):
    """
    Sing half of the phrases on each GPU at the same time, then add the two halves together
    (each half is silent where the other one sings). Returns a CompletedProcess-like result,
    or None if the split run failed (the caller then renders on one GPU).
    """
    procs = []
    for k, gpu in enumerate(gpus):
        out_dir = os.path.join(work, f"shard{k}")
        os.makedirs(out_dir, exist_ok=True)
        a = list(args)
        a[a.index("--output") + 1] = out_dir
        env = dict(os.environ, CUDA_VISIBLE_DEVICES=gpu)
        procs.append(subprocess.Popen(cmd + a + ["--shard", f"{k}/{len(gpus)}"], cwd=SEEDVC_DIR, env=env,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
    results = [(p,) + p.communicate() for p in procs]
    if any(p.returncode != 0 for p, _, _ in results):
        logger.warning("Seed-VC on both GPUs failed; singing on one GPU instead: "
                       + " | ".join((err or out)[-400:] for p, out, err in results if p.returncode != 0))
        return None
    mix, mix_sr = None, None
    for k in range(len(gpus)):
        files = glob.glob(os.path.join(work, f"shard{k}", "vc_*.wav"))
        if not files:
            return None
        y, sr = sf.read(files[0], dtype="float32", always_2d=True)
        if mix is None:
            mix, mix_sr = y, sr
        else:
            n = max(len(mix), len(y))
            mix = np.pad(mix, ((0, n - len(mix)), (0, 0))) + np.pad(y, ((0, n - len(y)), (0, 0)))
    sf.write(os.path.join(work, "vc_lyra_split.wav"), mix, mix_sr, subtype="FLOAT")
    for k in range(len(gpus)):
        shutil.rmtree(os.path.join(work, f"shard{k}"), ignore_errors=True)
    out_text = "\n".join(out for _, out, _ in results)
    return subprocess.CompletedProcess(cmd, 0, stdout=out_text, stderr="")


def _fit_reference(path: str, out_path: str, seconds: float = REFERENCE_SECONDS) -> str:
    """
    Voices whose reference is longer than `seconds` (older, 20-25 s ones) get a copy
    cut at the quietest moment near `seconds`, so Seed-VC keeps room for whole phrases.
    """
    info = sf.info(path)
    if info.duration <= seconds + 1.0:
        return path
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    lo, hi = int(sr * (seconds - 2.0)), min(len(y), int(sr * (seconds + 1.0)))
    win = int(sr * 0.05)
    energy = np.convolve(np.mean(y[lo:hi], axis=1) ** 2, np.ones(win) / win, mode="same")
    cut = lo + int(np.argmin(energy))
    clip = y[:cut].copy()
    fade = min(int(sr * 0.01), len(clip))
    clip[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)[:, None]
    sf.write(out_path, clip, sr, subtype="PCM_24")
    return out_path


def seedvc_steps_for(total_seconds: float) -> int:
    """
    Fine-tune length for the amount of clean singing available. Short runs copy
    the voice's colour; smooth, steady singing needs more steps.
    """
    minutes = total_seconds / 60.0
    if minutes < 3.0:
        return 1000
    return int(min(5000, max(2000, 250 * minutes)))


def finetune_seedvc(clip_paths: List[str], model_info: dict, steps: Optional[int] = None,
                    progress_cb: Optional[Callable[[float, str], None]] = None) -> Optional[tuple]:
    """Fine-tune the Seed-VC singing model on a voice's clips (1-30s each)."""
    if not seedvc_available():
        return None
    if not steps:
        total = 0.0
        for p in clip_paths:
            try:
                total += sf.info(p).duration
            except Exception:
                pass
        steps = seedvc_steps_for(total)
    run_name = f"lyra_{model_info['id']}"
    data_dir = tempfile.mkdtemp(prefix="lyra_seedvc_data_")
    for i, p in enumerate(clip_paths):
        shutil.copy(p, os.path.join(data_dir, f"{i:04d}.wav"))
    cmd = [
        _python(), "train.py",
        "--config", SEEDVC_SINGING_CONFIG,
        "--dataset-dir", data_dir,
        "--run-name", run_name,
        "--batch-size", "2",
        "--max-steps", str(int(steps)),
        "--max-epochs", "1000",
        "--save-every", str(int(steps)),
        "--num-workers", "0",
    ]
    if progress_cb:
        progress_cb(0.0, "Fine-tuning Seed-VC singing model on your voice...")
    proc = subprocess.run(cmd, cwd=SEEDVC_DIR, capture_output=True, text=True)
    shutil.rmtree(data_dir, ignore_errors=True)
    run_dir = os.path.join(SEEDVC_DIR, "runs", run_name)
    ckpt = os.path.join(run_dir, "ft_model.pth")
    if proc.returncode != 0 or not os.path.exists(ckpt):
        logger.warning(f"Seed-VC fine-tune failed: {proc.stderr[-1500:]}")
        return None
    dest = os.path.join(model_info["dir"], "seedvc")
    os.makedirs(dest, exist_ok=True)
    shutil.move(ckpt, os.path.join(dest, "ft_model.pth"))
    for cfg in glob.glob(os.path.join(run_dir, "*.yml")):
        shutil.copy(cfg, dest)
    shutil.rmtree(run_dir, ignore_errors=True)
    return seedvc_checkpoint(model_info)
