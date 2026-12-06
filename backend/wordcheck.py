"""
Word check: did the converted vocal keep the words?

Whisper (Hindi) reads every sung line twice, once from the original dry lead and once from the
converted lead, on the same time span. Lines whose words differ a lot are "weak spots": the voice
model blurred a consonant ("thahra" -> "tehra"), swallowed a word or cracked. studio_pipeline then
re-sings those lines with the other engine and keeps whichever version reads better.

Runs on the GPU when there is one (about 1-2 s per minute of song); on a CPU-only server it is slow
and is skipped unless asked for.
"""

import difflib
import logging
import os
import re
import threading
from typing import List, Optional

import numpy as np

logger = logging.getLogger(__name__)

MODEL_ID = os.environ.get("LYRA_WORDCHECK_MODEL", "openai/whisper-small")
WEAK_BELOW = 0.70          # similarity under this marks a line as unclear
MIN_CHARS = 4              # lines with fewer letters than this are not judged (ad-libs, "aa", "oh")

_LOCK = threading.Lock()
_MODEL = {"m": None, "p": None, "dev": None}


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
        dtype = torch.float16 if dev == "cuda" else torch.float32
        proc = WhisperProcessor.from_pretrained(MODEL_ID)
        try:  # newer transformers call it dtype, older ones torch_dtype
            model = WhisperForConditionalGeneration.from_pretrained(MODEL_ID, dtype=dtype)
        except TypeError:
            model = WhisperForConditionalGeneration.from_pretrained(MODEL_ID, torch_dtype=dtype)
        model = model.to(dev).eval()
        _MODEL.update(m=model, p=proc, dev=dev)
    return _MODEL["m"], _MODEL["p"], _MODEL["dev"]


def unload():
    with _LOCK:
        _MODEL.update(m=None, p=None, dev=None)
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


def transcribe(clips: List[np.ndarray], language: str = "hi", batch: int = 8) -> List[str]:
    """Text of each 16 kHz mono clip (each under 30 s)."""
    import torch
    with _LOCK:
        model, proc, dev = _load()
        out = []
        for i in range(0, len(clips), batch):
            part = [c.astype(np.float32) for c in clips[i:i + batch]]
            feats = proc(part, sampling_rate=16000, return_tensors="pt").input_features.to(dev, model.dtype)
            with torch.no_grad():
                ids = model.generate(feats, language=language, task="transcribe", max_new_tokens=120)
            out.extend(t.strip() for t in proc.batch_decode(ids, skip_special_tokens=True))
        return out


def phrases(y16: np.ndarray, sr: int = 16000, max_len: float = 12.0, min_len: float = 1.2) -> List[tuple]:
    """Sung lines of a dry vocal as (start_s, end_s): non-silent stretches, short gaps merged."""
    import librosa
    iv = librosa.effects.split(y16, top_db=32, frame_length=1024, hop_length=256)
    spans = []
    for a, b in iv / sr:
        if spans and a - spans[-1][1] < 0.45:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    out = []
    for a, b in spans:
        while b - a > max_len:                 # long stretches are cut into lines of <= max_len
            out.append((a, a + max_len * 0.75))
            a += max_len * 0.75
        if b - a >= min_len:
            out.append((a, b))
    return out


def _norm(text: str) -> str:
    return re.sub(r"[\W_]+", "", text.lower())


def similarity(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if not a and not b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def load16(path: str) -> np.ndarray:
    import librosa
    y, _ = librosa.load(path, sr=16000, mono=True)
    return y


def check(source_path: str, converted_path: str, language: str = "hi",
          spans: Optional[List[tuple]] = None) -> List[dict]:
    """
    Compare the words of every sung line. Returns one entry per line:
    {start, end, score, source_text, converted_text, weak}.
    """
    src = load16(source_path)
    conv = load16(converted_path)
    spans = spans or phrases(src)
    if not spans:
        return []
    cut = lambda y, a, b: y[int(a * 16000): int(b * 16000)]
    texts = transcribe([cut(src, a, b) for a, b in spans] + [cut(conv, a, b) for a, b in spans], language)
    n = len(spans)
    out = []
    for (a, b), ts, tc in zip(spans, texts[:n], texts[n:]):
        sc = similarity(ts, tc)
        judged = len(_norm(ts)) >= MIN_CHARS
        out.append({"start": round(float(a), 2), "end": round(float(b), 2), "score": round(sc, 2),
                    "source_text": ts, "converted_text": tc, "weak": bool(judged and sc < WEAK_BELOW)})
    return out


def score_clip(source_clip: np.ndarray, converted_clip: np.ndarray, language: str = "hi") -> tuple:
    """(similarity, source_text, converted_text) for one line."""
    ts, tc = transcribe([source_clip, converted_clip], language)
    return similarity(ts, tc), ts, tc
