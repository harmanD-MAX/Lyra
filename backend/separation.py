"""
Pro vocal separation chain built on the bundled pymss (RoFormer) toolkit.

    mix ──► vocals / instrumental   (Mel-Band / BS RoFormer, far cleaner than htdemucs)
    vocals ──► lead / backing       (karaoke RoFormer: harmonies & chorus stay unconverted)
    lead ──► dry lead               (de-reverb / de-echo: RVC turns reverb tails into mush)

Every stage falls back gracefully: if a model can't be downloaded or loaded,
the chain uses the previous stage's output (and Demucs for the first stage).
Model choices can be overridden with environment variables.
"""

import os
import sys
import logging
from typing import Optional

import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOOLS_DIR = os.path.join(BASE_DIR, "tools")
SEPARATION_MODELS_DIR = os.environ.get("LYRA_SEPARATION_MODELS", os.path.join(BASE_DIR, "models", "separation"))

import resources

_DEFAULTS = resources.SEPARATION_MODELS[resources.PROFILE]
VOCAL_MODEL = os.environ.get("LYRA_VOCAL_MODEL", _DEFAULTS["vocals"])
KARAOKE_MODEL = os.environ.get("LYRA_KARAOKE_MODEL", _DEFAULTS["karaoke"])
DEREVERB_MODEL = os.environ.get("LYRA_DEREVERB_MODEL", _DEFAULTS["dereverb"])
# Seed-VC copies any echo it hears into slurred words, so its input gets the stronger model
DEREVERB_STRONG_MODEL = os.environ.get("LYRA_DEREVERB_STRONG_MODEL", "dereverb_mel_band_roformer_anvuew_sdr_19.1729")
DOWNLOAD_SOURCE = os.environ.get("LYRA_MODEL_SOURCE", "huggingface")

STEM_SR = 44100


def _import_pymss():
    if TOOLS_DIR not in sys.path:
        sys.path.insert(0, TOOLS_DIR)
    import pymss  # noqa: F401
    return pymss


def _pick(results: dict, *names: str) -> Optional[np.ndarray]:
    lower = {k.lower(): v for k, v in results.items()}
    for n in names:
        if n.lower() in lower:
            return lower[n.lower()]
    return None


def _to_channels_first(audio: np.ndarray) -> np.ndarray:
    audio = np.asarray(audio, dtype=np.float32)
    if audio.ndim == 1:
        return np.stack([audio, audio], axis=0)
    if audio.shape[0] > audio.shape[1]:
        audio = audio.T
    return audio


def _run_model(model_name: str, mix_cf: np.ndarray, progress_cb=None, label: str = "",
               pct_start: int = 25, pct_end: int = 55) -> dict:
    """Run one pymss model on a (channels, samples) array at 44.1 kHz."""
    pymss = _import_pymss()
    os.makedirs(SEPARATION_MODELS_DIR, exist_ok=True)
    if progress_cb and label:
        progress_cb(pct_start, label)
    # Never fill the disk with a model download
    entry = pymss.get_model_entry(model_name)
    try:
        pymss.resolve_model(model_name, model_dir=SEPARATION_MODELS_DIR, require_supported=True, require_exists=True)
        downloaded = True
    except Exception:
        downloaded = False
    if not downloaded and not resources.has_room_for(int(entry.size_bytes or 0), f"separation model {model_name}"):
        raise RuntimeError(f"Not enough free disk space to download {model_name}")
    params = {"normalize": False}
    if resources.LITE:
        params["batch_size"] = 1  # lower peak memory
        params["mps_mlx_clear_cache"] = True
    sep = pymss.MSSeparator.from_model_name(
        model_name,
        model_dir=SEPARATION_MODELS_DIR,
        download=not downloaded,
        source=DOWNLOAD_SOURCE,
        device="auto",
        inference_params=params,
    )
    if progress_cb:
        def _chunk_cb(done, total, msg=""):
            if total > 0:
                chunk_pct = int(min(99, max(1, (done / total) * 100)))
                pipe_pct = int(pct_start + (done / total) * (pct_end - pct_start))
                progress_cb(pipe_pct, f"{label} ({chunk_pct}%)")
        sep.progress_callback = _chunk_cb
    try:
        results = sep.separate(mix_cf, pbar=False)
    finally:
        try:
            sep.close()
        except Exception:
            pass
        del sep
        _clear()
    return {k: _to_channels_first(v) for k, v in results.items()}


def _clear():
    import gc
    gc.collect()
    try:
        import mlx.core as mx
        if hasattr(mx, "metal") and hasattr(mx.metal, "clear_cache"):
            mx.metal.clear_cache()
    except Exception:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        elif torch.backends.mps.is_available():
            torch.mps.empty_cache()
    except Exception:
        pass


def _write(path: str, audio_cf: np.ndarray, sr: int = STEM_SR) -> str:
    data = audio_cf.T
    peak = float(np.max(np.abs(data))) if data.size else 0.0
    if peak > 0.99:
        data = data / peak * 0.98
    sf.write(path, data, sr, subtype="PCM_24")
    return path


def load_stereo_44k(path: str) -> np.ndarray:
    audio, sr = sf.read(path, always_2d=True)
    audio = audio.T.astype(np.float32)
    if sr != STEM_SR:
        import librosa
        audio = librosa.resample(audio, orig_sr=sr, target_sr=STEM_SR)
    if audio.shape[0] == 1:
        audio = np.vstack([audio, audio])
    return audio[:2]


def gate_bleed_between_phrases(audio_cf: np.ndarray, sr: int, range_db: float = 42.0,
                               max_cut_db: float = 9.0, hold_ms: float = 300.0) -> np.ndarray:
    """
    Gently lower leftover music bleed in the gaps between sung phrases of a
    separated lead (channels, samples). A voice converter turns that bleed into
    mumbles and false notes. Anything within `range_db` of the vocal's loud
    level passes untouched; quieter parts are expanded down by at most
    `max_cut_db`. It stays fully open for `hold_ms` around any singing, so soft
    word endings, breaths and consonants are never turned down: only the
    middle of real pauses is.
    """
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    mono = np.mean(audio_cf, axis=0)
    hop = max(1, int(sr * 0.001))
    n_blocks = len(mono) // hop
    if n_blocks < 100:
        return audio_cf
    blocks = mono[: n_blocks * hop].reshape(n_blocks, hop)
    env = np.sqrt(uniform_filter1d(np.mean(blocks ** 2, axis=1), size=20) + 1e-12)
    level_db = 20.0 * np.log10(env)
    loud_db = np.percentile(level_db, 95)
    threshold = loud_db - range_db
    gain_db = np.clip(level_db - threshold, -max_cut_db, 0.0)  # 1:2 expansion below threshold
    hold = int(hold_ms) * 2 + 1                     # 1 block = 1 ms; open for hold_ms either side of singing
    gain_db = maximum_filter1d(gain_db, size=hold)
    gain_db = uniform_filter1d(gain_db, size=80)    # slow, smooth moves, no chatter
    gain = 10.0 ** (gain_db / 20.0)
    per_sample = np.interp(np.arange(audio_cf.shape[1]), np.arange(n_blocks) * hop + hop / 2.0, gain)
    return (audio_cf * per_sample[None, :]).astype(audio_cf.dtype)


# Second vocal model for old recordings: a different architecture makes different mistakes,
# so keeping the quieter estimate of the two per time-frequency bin removes most bleed.
ENSEMBLE_MODEL = os.environ.get("LYRA_ENSEMBLE_MODEL", resources.SEPARATION_MODELS["lite"]["vocals"])


def _ensemble_vocals(mix: np.ndarray, vocals: np.ndarray, progress_cb=None) -> tuple:
    """Combine `vocals` with a second model's vocals (minimum magnitude, first model's phase)."""
    import librosa
    if ENSEMBLE_MODEL == VOCAL_MODEL:
        raise RuntimeError("no different second model")
    res = _run_model(ENSEMBLE_MODEL, mix, progress_cb, "Old song: second vocal model for a cleaner vocal...",
                     pct_start=36, pct_end=46)
    v2 = _pick(res, "vocals", "vocal")
    if v2 is None:
        raise RuntimeError("second model gave no vocal")
    n = min(vocals.shape[1], v2.shape[1])
    out = []
    for ch in range(vocals.shape[0]):
        a = librosa.stft(vocals[ch, :n], n_fft=2048, hop_length=512)
        b = librosa.stft(v2[min(ch, v2.shape[0] - 1), :n], n_fft=2048, hop_length=512)
        mag = np.minimum(np.abs(a), np.abs(b))
        out.append(librosa.istft(mag * np.exp(1j * np.angle(a)), hop_length=512, length=n))
    v = np.stack(out).astype(np.float32)
    return v, (mix[:, :n] - v)


def separate_pro(
    audio_path: str,
    output_dir: str,
    has_music: bool = True,
    split_backing: bool = True,
    dereverb: bool = True,
    dereverb_model: Optional[str] = None,
    gate_bleed: bool = False,
    progress_cb=None,
    ensemble: bool = False,
) -> dict:
    """
    Returns paths:
        vocals_path         full vocal stem (lead + backing)
        lead_path           lead vocal (what gets converted)
        lead_dry_path       lead with reverb/echo removed (converter input)
        backing_path        backing vocals ("" if not split)
        instrumental_path   instrumental ("" if input had no music)
        accompaniment_path  instrumental + backing vocals (what the lead sits on)
        engine              which separator produced the first split
    """
    os.makedirs(output_dir, exist_ok=True)

    def report(pct, msg):
        if progress_cb:
            progress_cb(pct if pct is not None else 40, msg)

    out = {
        "vocals_path": os.path.join(output_dir, "vocals.wav"),
        "lead_path": os.path.join(output_dir, "vocals_lead.wav"),
        "lead_dry_path": os.path.join(output_dir, "vocals_lead_dry.wav"),
        "backing_path": "",
        "instrumental_path": "",
        "accompaniment_path": "",
        "engine": "none",
    }

    mix = load_stereo_44k(audio_path)

    # Stage 1: vocals / instrumental
    vocals = None
    inst = None
    multi_stage = bool(split_backing or dereverb)
    s1_end = 46 if multi_stage else 56
    if has_music:
        try:
            res = _run_model(VOCAL_MODEL, mix, progress_cb, "Isolating vocals with Mel-Band RoFormer...",
                             pct_start=25, pct_end=s1_end)
            vocals = _pick(res, "vocals", "vocal")
            inst = _pick(res, "instrumental", "other", "no_vocals")
            if vocals is not None and inst is None:
                inst = mix[:, : vocals.shape[1]] - vocals
            out["engine"] = f"roformer:{VOCAL_MODEL}"
            if ensemble and vocals is not None:
                try:
                    vocals, inst = _ensemble_vocals(mix, vocals, progress_cb)
                    out["engine"] += f"+{ENSEMBLE_MODEL}"
                except Exception as e_ens:
                    logger.warning(f"Second vocal model skipped: {e_ens}")
        except Exception as e:
            logger.warning(f"RoFormer vocal separation unavailable ({e}); falling back to Demucs")
            vocals = None
        if vocals is None:
            import audio_processor
            demucs_dir = os.path.join(output_dir, "_demucs")
            stems = audio_processor.separate_stems_demucs(audio_path, demucs_dir, progress_cb=progress_cb)
            vocals = load_stereo_44k(stems["vocals_path"])
            inst = load_stereo_44k(stems["instrumental_path"])
            out["engine"] = "demucs:htdemucs"
        report(s1_end, "Vocal and instrumental stems extracted.")
    else:
        vocals = mix
    _write(out["vocals_path"], vocals)
    if inst is not None:
        out["instrumental_path"] = _write(os.path.join(output_dir, "instrumental.wav"), inst)

    # Stage 2: lead / backing
    lead = vocals
    backing = None
    if split_backing:
        try:
            res = _run_model(KARAOKE_MODEL, vocals, progress_cb, "Splitting lead vocal from backing harmonies...",
                             pct_start=47, pct_end=51)
            lead_c = _pick(res, "vocals", "lead", "karaoke")
            back_c = _pick(res, "instrumental", "backing_vocal", "other")
            if lead_c is not None:
                lead = lead_c
                backing = back_c if back_c is not None else vocals[:, : lead.shape[1]] - lead
                out["backing_path"] = _write(os.path.join(output_dir, "vocals_backing.wav"), backing)
            report(51, "Lead and backing vocals separated.")
        except Exception as e:
            logger.warning(f"Lead/backing split skipped: {e}")
    _write(out["lead_path"], lead)

    # Stage 3: de-reverb / de-echo the lead
    lead_dry = lead
    if dereverb:
        try:
            try:
                res = _run_model(dereverb_model or DEREVERB_MODEL, lead, progress_cb,
                                 "Removing reverb & echo from the lead vocal...", pct_start=52, pct_end=56)
            except Exception as e_strong:
                if not dereverb_model or dereverb_model == DEREVERB_MODEL:
                    raise
                logger.warning(f"Strong de-reverb unavailable ({e_strong}); using the standard one")
                res = _run_model(DEREVERB_MODEL, lead, progress_cb, "Removing reverb & echo from the lead vocal...",
                                 pct_start=52, pct_end=56)
            dry = _pick(res, "noreverb", "dry", "no reverb", "vocals")
            if dry is not None:
                lead_dry = dry
            report(56, "Lead vocal cleaned (reverb tails removed).")
        except Exception as e:
            logger.warning(f"De-reverb skipped: {e}")
    if gate_bleed:
        try:
            lead_dry = gate_bleed_between_phrases(lead_dry, STEM_SR)
        except Exception as e:
            logger.warning(f"Bleed gate skipped: {e}")
    _write(out["lead_dry_path"], lead_dry)

    # Accompaniment = instrumental + original backing vocals
    if inst is not None or backing is not None:
        parts = [p for p in (inst, backing) if p is not None]
        n = min(p.shape[1] for p in parts)
        acc = sum(p[:, :n] for p in parts)
        out["accompaniment_path"] = _write(os.path.join(output_dir, "accompaniment.wav"), acc)

    return out
