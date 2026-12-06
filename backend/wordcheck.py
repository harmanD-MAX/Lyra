"""
Word check: did the converted vocal keep the words?

1. Whisper reads the original dry lead once, as a whole, and returns the sung lines with their
   real start and end times (so a line's text and its timestamp always belong together).
2. The same time span of the converted lead is read again.
3. The two texts are compared. A line is only judged when both readings look like real lyrics:
   Whisper on singing sometimes gets stuck in a loop ("ये ये ये ये...") or invents text in quiet
   parts, and those lines are skipped instead of being reported as unclear.

studio_pipeline then re-sings unclear lines (other engine, or clearer settings) and keeps
whichever version reads better.

Uses Whisper large-v3-turbo on a GPU (much better on Hindi singing), whisper-small on a CPU.
"""

import difflib
import logging
import os
import re
import threading
from typing import List, Optional

import numpy as np

logger = logging.getLogger(__name__)

GPU_MODEL = "openai/whisper-large-v3-turbo"
CPU_MODEL = "openai/whisper-small"
WEAK_BELOW = 0.60          # similarity under this marks a line as unclear
MIN_CHARS = 4              # lines with fewer letters than this are not judged (ad-libs, "aa", "oh")
MAX_LINE_S = 14.0          # longer readings are split by time so the text stays near its moment

_LOCK = threading.Lock()
_MODEL = {"m": None, "p": None, "dev": None, "id": None}


def available() -> bool:
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        return True
    except Exception:
        return False


def has_gpu() -> bool:
    try:
        import torch
        return torch.cuda.is_available() or (hasattr(torch.backends, "mps") and torch.backends.mps.is_available())
    except Exception:
        return False


def _load():
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor
    if _MODEL["m"] is None:
        dev = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")
        model_id = os.environ.get("LYRA_WORDCHECK_MODEL") or (GPU_MODEL if dev != "cpu" else CPU_MODEL)
        dtype = torch.float16 if dev == "cuda" else torch.float32
        proc = WhisperProcessor.from_pretrained(model_id)
        try:  # newer transformers call it dtype, older ones torch_dtype
            model = WhisperForConditionalGeneration.from_pretrained(model_id, dtype=dtype)
        except TypeError:
            model = WhisperForConditionalGeneration.from_pretrained(model_id, torch_dtype=dtype)
        model = model.to(dev).eval()
        _MODEL.update(m=model, p=proc, dev=dev, id=model_id)
    return _MODEL["m"], _MODEL["p"], _MODEL["dev"]


def unload():
    with _LOCK:
        _MODEL.update(m=None, p=None, dev=None, id=None)
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


GEN = dict(task="transcribe", num_beams=1, do_sample=False, repetition_penalty=1.15, max_new_tokens=160)


def transcribe(clips: List[np.ndarray], language: str = "hi", batch: int = 8) -> List[str]:
    """Text of each 16 kHz mono clip (each under 30 s)."""
    import torch
    with _LOCK:
        model, proc, dev = _load()
        out = []
        for i in range(0, len(clips), batch):
            part = [c.astype(np.float32) if len(c) >= 1600 else np.zeros(1600, np.float32) for c in clips[i:i + batch]]
            feats = proc(part, sampling_rate=16000, return_tensors="pt").input_features.to(dev, model.dtype)
            with torch.no_grad():
                ids = model.generate(feats, language=language, **GEN)
            out.extend(t.strip() for t in proc.batch_decode(ids, skip_special_tokens=True))
        return out


def _active(y16: np.ndarray, a: float, b: float) -> float:
    """Share of 50 ms frames in [a, b] that hold singing (not silence)."""
    seg = y16[int(a * 16000): int(b * 16000)]
    if len(seg) < 800:
        return 0.0
    hop = 800
    n = len(seg) // hop
    rms = np.sqrt(np.mean(seg[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-12)
    floor = np.sqrt(np.mean(y16 ** 2) + 1e-12) * 0.1
    return float(np.mean(rms > floor))


def source_lines(y16: np.ndarray, language: str = "hi") -> List[dict]:
    """
    Sung lines of the original vocal with Whisper's own timestamps: [{start, end, text}].
    Long readings are split in time; readings over silence (invented text) are dropped.
    """
    from transformers import pipeline
    with _LOCK:
        model, proc, dev = _load()
        asr = pipeline("automatic-speech-recognition", model=model, tokenizer=proc.tokenizer,
                       feature_extractor=proc.feature_extractor, chunk_length_s=30, batch_size=4,
                       device=0 if dev == "cuda" else dev)
        res = asr({"raw": y16.astype(np.float32), "sampling_rate": 16000}, return_timestamps=True,
                  generate_kwargs={"language": language, **{k: v for k, v in GEN.items() if k != "max_new_tokens"}})
    total = len(y16) / 16000
    lines = []
    for ch in res.get("chunks") or []:
        a, b = ch.get("timestamp") or (None, None)
        text = (ch.get("text") or "").strip()
        if a is None or not text:
            continue
        b = min(total, b if b is not None else a + 5.0)
        if b - a < 0.6 or _active(y16, a, b) < 0.25:
            continue
        if b - a > MAX_LINE_S:               # too long to trust the text's place: read each piece on its own
            while b - a > MAX_LINE_S:
                lines.append({"start": float(a), "end": float(a + MAX_LINE_S * 0.6), "text": ""})
                a += MAX_LINE_S * 0.6
            lines.append({"start": float(a), "end": float(b), "text": ""})
        else:
            lines.append({"start": float(a), "end": float(b), "text": text})
    # long lines got split above with no text of their own: read those pieces separately
    blanks = [l for l in lines if not l["text"]]
    if blanks:
        for l, t in zip(blanks, transcribe([y16[int(l["start"] * 16000): int(l["end"] * 16000)] for l in blanks], language)):
            l["text"] = t
    return lines


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def looks_real(text: str, seconds: float) -> bool:
    """False for Whisper loops ("ये ये ये ये...") and other readings that cannot be real lyrics."""
    words = text.split()
    letters = len(_norm(text))
    if letters < MIN_CHARS:
        return False
    if letters / max(seconds, 0.5) > 28:                      # far more text than can be sung in the time
        return False
    if len(words) >= 6 and len(set(words)) / len(words) < 0.45:
        return False
    if re.search(r"(\S{1,8})(\s+\1){4,}", text):              # the same short word five times in a row
        return False
    return True


def similarity(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def judge(source_text: str, converted_text: str, seconds: float) -> tuple:
    """(score, judged): judged is False when either reading is not trustworthy."""
    ok = looks_real(source_text, seconds) and looks_real(converted_text, seconds)
    return similarity(source_text, converted_text), ok


def load16(path: str) -> np.ndarray:
    import librosa
    y, _ = librosa.load(path, sr=16000, mono=True)
    return y


def check(source_path: str, converted_path: str, language: str = "hi") -> List[dict]:
    """
    Compare the words of every sung line. Returns one entry per line:
    {start, end, score, source_text, converted_text, judged, weak}.
    """
    src = load16(source_path)
    conv = load16(converted_path)
    lines = source_lines(src, language)
    if not lines:
        return []
    # Whisper's line times are only approximate, so the original is read again from exactly the same
    # window as the converted vocal: both texts then always describe the same moment
    cut = lambda y, l: y[int(l["start"] * 16000): int(l["end"] * 16000)]
    n = len(lines)
    texts = transcribe([cut(src, l) for l in lines] + [cut(conv, l) for l in lines], language)
    out = []
    for l, ts, tc in zip(lines, texts[:n], texts[n:]):
        sc, judged = judge(ts, tc, l["end"] - l["start"])
        out.append({"start": round(l["start"], 2), "end": round(l["end"], 2), "score": round(sc, 2),
                    "source_text": ts, "converted_text": tc, "judged": judged,
                    "weak": bool(judged and sc < WEAK_BELOW)})
    return out


def score_clip(source_text: str, converted_clip: np.ndarray, seconds: float, language: str = "hi") -> tuple:
    """(similarity, judged, converted_text) for one line against its known original text."""
    tc = transcribe([converted_clip], language)[0]
    sc, judged = judge(source_text, tc, seconds)
    return sc, judged, tc


def phrases(y16: np.ndarray, sr: int = 16000, max_len: float = 10.0, min_len: float = 1.2) -> List[tuple]:
    """Sung stretches by loudness only (used when Whisper is off): [(start_s, end_s)]."""
    import librosa
    iv = librosa.effects.split(y16, top_db=30, frame_length=1024, hop_length=256)
    spans = []
    for a, b in iv / sr:
        if spans and a - spans[-1][1] < 0.35:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    out = []
    for a, b in spans:
        while b - a > max_len:
            out.append((a, a + max_len * 0.7))
            a += max_len * 0.7
        if b - a >= min_len:
            out.append((a, b))
    return out
