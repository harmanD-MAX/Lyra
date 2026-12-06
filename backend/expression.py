"""
Expression transfer: put the original singer's dynamics, breaths and consonants back onto a
converted vocal.

Voice models (RVC, Seed-VC) are best at medium-loud sung vowels. They tend to:
- flatten dynamics, so soft, intimate lines come out as loud as the chorus;
- turn breaths and whispers into hoarse noise;
- blur unvoiced consonant noise, most of all Hindi aspirated sounds (the "h" in ठ, थ, ध, भ, ह),
  so "thahra" is heard as "tehra".

Consonant noise and breaths carry almost nothing of a singer's identity, so taking them from the
original (dry, de-reverbed) lead is safe. Both files are on the same timeline, because the
converters keep timing frame for frame.

apply(source, converted, out) writes the result; every step is optional.
"""

import logging
from typing import Optional

import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d

logger = logging.getLogger(__name__)

HOP_S = 0.010
WIN_S = 0.040


def _mono(y: np.ndarray) -> np.ndarray:
    return y.mean(axis=1) if y.ndim > 1 else y


def _frame_rms(y: np.ndarray, hop: int, win: int) -> np.ndarray:
    pad = np.pad(y, (win // 2, win // 2))
    n = 1 + (len(pad) - win) // hop
    idx = np.arange(win)[None, :] + hop * np.arange(n)[:, None]
    return np.sqrt(np.mean(pad[idx] ** 2, axis=1) + 1e-12)


def _to_samples(env: np.ndarray, hop: int, n: int) -> np.ndarray:
    x = np.arange(len(env)) * hop
    return np.interp(np.arange(n), x, env)


def _highpass(y: np.ndarray, sr: int, hz: float) -> np.ndarray:
    from scipy.signal import butter, sosfiltfilt
    sos = butter(4, hz / (sr / 2), btype="high", output="sos")
    return sosfiltfilt(sos, y, axis=0)


def _presence(y: np.ndarray, sr: int, amount: float) -> np.ndarray:
    """+~2.5 dB around 2.5-5 kHz (word clarity), +~2 dB above 9 kHz (air), sibilance tamed."""
    from scipy.signal import butter, sosfiltfilt
    nyq = sr / 2
    mid = sosfiltfilt(butter(2, [2500 / nyq, min(5000, nyq - 100) / nyq], btype="band", output="sos"), y, axis=0)
    air = sosfiltfilt(butter(2, min(9000, nyq - 200) / nyq, btype="high", output="sos"), y, axis=0)
    out = y + amount * (0.33 * mid + 0.26 * air)
    # de-esser: where the 5-9 kHz band jumps well above the voice's level, turn that band down
    hop, win = int(sr * HOP_S), int(sr * WIN_S)
    ess = sosfiltfilt(butter(2, [5000 / nyq, min(9000, nyq - 200) / nyq], btype="band", output="sos"), out, axis=0)
    e_env = _frame_rms(_mono(ess), hop, win)
    v_env = _frame_rms(_mono(out), hop, win)
    over = np.clip((e_env / (v_env + 1e-9)) / 0.45 - 1.0, 0.0, 1.0)       # 0 = fine, 1 = harsh "s"
    cut = 1.0 - 0.6 * gaussian_filter1d(over, sigma=1.5)
    g = _to_samples(cut, hop, len(out))
    return out - ess * (1.0 - g)[:, None]


def noise_frames(y: np.ndarray, sr: int, hop: int, win: int) -> tuple:
    """
    Per frame: (consonant/breath mask 0..1, breath mask 0..1) of a dry vocal.
    Noise-like frames have a high zero-crossing rate and a flat spectrum; breaths are the
    quiet ones among them.
    """
    import librosa
    zcr = librosa.feature.zero_crossing_rate(y, frame_length=win, hop_length=hop, center=True)[0]
    flat = librosa.feature.spectral_flatness(y=y, n_fft=max(512, 1 << (win - 1).bit_length()),
                                             hop_length=hop, center=True)[0]
    rms = _frame_rms(y, hop, win)
    n = min(len(zcr), len(flat), len(rms))
    zcr, flat, rms = zcr[:n], flat[:n], rms[:n]
    db = 20 * np.log10(rms + 1e-9)
    loud = np.percentile(db, 95)
    audible = db > loud - 45
    noisy = np.clip((zcr - 0.12) / 0.15, 0, 1) * np.clip((flat - 0.05) / 0.25, 0, 1)
    noisy = np.where(audible, noisy, 0.0)
    breath = noisy * np.clip((loud - 20 - db) / 10, 0, 1)
    return gaussian_filter1d(noisy, 1.5), gaussian_filter1d(breath, 1.5)


def apply(source: str, converted: str, out: str, loudness: float = 0.7, consonants: float = 0.6,
          breaths: float = 0.5, lowpass_hz: Optional[float] = None, presence: float = 0.0) -> dict:
    """
    loudness:   0..1, how much of the original's loud/soft shape is copied
    consonants: 0..1, how much original consonant noise (above 1.5 kHz) is mixed in
    breaths:    0..1, how much of the original breaths replaces the converted ones
    lowpass_hz: soften the top end to match an old recording (None: off)
    presence:   0..1, word clarity (2.5-5 kHz) and air (above 9 kHz) lift, with a de-esser
    """
    import librosa
    conv, sr = sf.read(converted, dtype="float32", always_2d=True)
    src, ssr = sf.read(source, dtype="float32", always_2d=True)
    src = _mono(src)
    if ssr != sr:
        src = librosa.resample(src, orig_sr=ssr, target_sr=sr)
    n = len(conv)
    src = np.pad(src, (0, max(0, n - len(src))))[:n]
    c = _mono(conv)
    hop, win = int(sr * HOP_S), int(sr * WIN_S)
    report = {}

    # 1. loud / soft shape of the original
    if loudness > 0:
        rs = _frame_rms(src, hop, win)
        rc = _frame_rms(c, hop, win)
        m = min(len(rs), len(rc))
        rs, rc = rs[:m], rc[:m]
        sung = rs > np.percentile(rs, 30)
        ref_s = np.percentile(rs[sung], 90) if sung.any() else rs.max()
        ref_c = np.percentile(rc[sung], 90) if sung.any() else rc.max()
        ratio_db = 20 * np.log10((rs / ref_s + 1e-6) / (rc / ref_c + 1e-6))
        ratio_db = np.where(rc > 1e-4, ratio_db, 0.0)      # never lift near-silence
        gain_db = np.clip(gaussian_filter1d(ratio_db, sigma=4) * loudness, -14.0, 4.0)
        g = 10 ** (_to_samples(gain_db, hop, n) / 20)
        conv = conv * g[:, None]
        report["loudness_range_db"] = round(float(np.percentile(gain_db, 95) - np.percentile(gain_db, 5)), 1)

    # 2. consonants and breaths from the original
    if consonants > 0 or breaths > 0:
        noisy, breath = noise_frames(src, sr, hop, win)
        noisy_s = _to_samples(noisy, hop, n)
        breath_s = _to_samples(breath, hop, n)
        hi = _highpass(src, sr, 1500.0)
        mix = consonants * noisy_s * hi + breaths * breath_s * src
        duck = 1.0 - 0.6 * breaths * breath_s          # the model's fake breath is turned down
        conv = conv * duck[:, None] + mix[:, None]
        report["consonant_share"] = round(float((noisy > 0.3).mean()), 3)

    # 3. word clarity and air: a gentle lift where consonants and breath live, then a de-esser
    #    so the lift never turns "s" and "sh" harsh
    if presence > 0 and not lowpass_hz:
        conv = _presence(conv, sr, presence)
        report["presence"] = round(float(presence), 2)

    # 4. match an old recording's duller top end
    if lowpass_hz:
        from scipy.signal import butter, sosfiltfilt
        sos = butter(4, min(lowpass_hz, sr / 2 - 100) / (sr / 2), btype="low", output="sos")
        conv = sosfiltfilt(sos, conv, axis=0)
        report["lowpass_hz"] = int(lowpass_hz)

    peak = float(np.max(np.abs(conv))) or 1.0
    if peak > 0.99:
        conv = conv * (0.99 / peak)
    sf.write(out, conv.astype(np.float32), sr, subtype="PCM_24")
    return report
