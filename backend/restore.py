"""
Old song mode: restore an old (1950s-1990s) recording before it is converted.

Old Hindi film songs (Kishore Kumar, Mohammed Rafi, Lata Mangeshkar...) trip up every later step:
- tape hiss and crackle are heard by the voice model as part of the voice;
- the recording has no top end (often nothing above 8-12 kHz) and is often mono;
- tapes were often copied at a slightly wrong speed, so the song sits between two keys
  and the pitch fixer pulls notes the wrong way;
- lots of room echo, and an orchestra that leaks into the separated vocal.

detect() says whether a song looks old; fix_tape_speed() moves it back to standard tuning
(A = 440 Hz) by playing it a little faster or slower, as a tape machine would; denoise()
removes steady hiss from the separated vocal.
"""

import logging
from typing import Optional

import numpy as np
import soundfile as sf

logger = logging.getLogger(__name__)


def _load_mono(path: str, sr: int = 22050, seconds: float = 120.0) -> tuple:
    import librosa
    y, _ = librosa.load(path, sr=sr, mono=False, duration=seconds)
    stereo = y if y.ndim == 2 else None
    return (y.mean(axis=0) if y.ndim == 2 else y), stereo, sr


def rolloff_hz(path: str) -> float:
    """
    Where the recording's top end stops: the highest frequency band still within 35 dB of the
    loudest band (hiss is a flat, low floor, so it does not count as real top end).
    """
    import librosa
    y, sr = librosa.load(path, sr=44100, mono=True, duration=120.0)
    S = np.abs(librosa.stft(y, n_fft=4096, hop_length=2048))
    rms = S.mean(axis=0)
    spec = S[:, rms > np.percentile(rms, 50)].mean(axis=1) if S.shape[1] > 4 else S.mean(axis=1)
    db = 20 * np.log10(spec + 1e-9)
    freqs = librosa.fft_frequencies(sr=sr, n_fft=4096)
    floor = np.percentile(db[freqs > 16000], 50)          # hiss / noise level at the very top
    band = db > max(db.max() - 35, floor + 10)
    return float(freqs[np.nonzero(band)[0].max()]) if band.any() else float(sr / 2)


def tuning_cents(path: str) -> float:
    """How far the song is from standard tuning, in cents (-50..+50)."""
    import librosa
    y, _, sr = _load_mono(path)
    # estimate_tuning gives a fraction of one bin; with 12 bins per octave a bin is 100 cents
    return float(librosa.estimate_tuning(y=y, sr=sr, bins_per_octave=12, resolution=0.01) * 100.0)


def detect(path: str) -> dict:
    """Old-recording signs: vintage is True when the top end is missing (or a mono song with a dull top)."""
    y, stereo, sr = _load_mono(path, seconds=90.0)
    mono = True
    if stereo is not None:
        l, r = stereo[0], stereo[1]
        denom = np.sqrt(np.sum(l * l) * np.sum(r * r)) + 1e-12
        mono = float(np.sum(l * r) / denom) > 0.985
    top = rolloff_hz(path)
    cents = tuning_cents(path)
    # old tape / vinyl rarely carries anything above ~12 kHz; most songs before the 70s are mono
    vintage = top < 12500 or (mono and top < 16000)
    return {"vintage": bool(vintage), "rolloff_hz": round(top), "mono": bool(mono), "tuning_cents": round(cents, 1)}


def fix_tape_speed(path: str, out: str, cents: float) -> str:
    """Play the song slower/faster by `cents` so it lands on standard tuning (pitch and tempo move together)."""
    import librosa
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    rate = 2 ** (-cents / 1200.0)                     # < 1: slower and lower
    y2 = librosa.resample(y.T, orig_sr=sr, target_sr=int(round(sr / rate)), res_type="soxr_hq").T
    sf.write(out, y2, sr, subtype="PCM_24")
    return out


def denoise(path: str, out: str, strength: float = 1.0) -> dict:
    """
    Remove steady hiss from a vocal stem (spectral gating). The noise print is taken from
    the quietest moments; sung parts keep their detail, only the hiss floor is pulled down.
    """
    import librosa
    from scipy.ndimage import uniform_filter1d
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    n_fft, hop = 2048, 512
    outs = []
    for ch in range(y.shape[1]):
        S = librosa.stft(y[:, ch], n_fft=n_fft, hop_length=hop)
        mag = np.abs(S)
        frame_db = 20 * np.log10(mag.mean(axis=0) + 1e-9)
        quiet = frame_db <= np.percentile(frame_db, 10)
        noise = np.median(mag[:, quiet], axis=1, keepdims=True) if quiet.sum() >= 5 else np.percentile(mag, 10, axis=1, keepdims=True)
        # soft mask: bins well above the noise print pass, the rest is pulled toward silence
        snr = mag / (noise * (1.0 + 1.5 * strength) + 1e-9)
        mask = np.clip((snr - 1.0) / 2.0, 0.0, 1.0)
        mask = uniform_filter1d(uniform_filter1d(mask, 3, axis=0), 5, axis=1)
        floor = 0.12
        mask = floor + (1 - floor) * mask
        outs.append(librosa.istft(S * mask, hop_length=hop, length=y.shape[0]))
    sf.write(out, np.stack(outs, axis=1), sr, subtype="PCM_24")
    return {"noise_db": round(float(20 * np.log10(np.mean(noise) + 1e-9)), 1)}
