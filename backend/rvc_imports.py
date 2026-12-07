"""
Ready-made RVC models for a built-in singer, imported from a link or uploaded files.

Lots of RVC v2 models of the same singer are shared online, and some are trained far longer on
cleaner audio than the one ReCover downloads. This lets you add several, switch between them
and the original, and keep the best one, without any training.

Each import lives in <voice dir>/rvc_imports/<id>/ (model.pth, optional model.index, meta.json);
<voice dir>/rvc_imports/active.json says which one is in use ("original" when none).
voices.resolve_model() hands out the active one.

Safety: model files are loaded with torch.load(weights_only=True) first. A file that needs more
than plain weights (it would run code when loaded) is refused.
"""

import json
import logging
import os
import re
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from typing import List, Optional

logger = logging.getLogger(__name__)

MAX_DOWNLOAD = 1_500_000_000          # bytes
MAX_MODEL_FILE = 400_000_000          # an inference .pth is ~55 MB (48k) / ~100 MB; G_/D_ training files are bigger


def _builtin(model_id: str) -> dict:
    import audio_processor
    info = audio_processor.AVAILABLE_MODELS.get(model_id)
    if not info:
        raise KeyError(model_id)
    return info


def root(model_id: str) -> str:
    d = os.path.join(_builtin(model_id)["dir"], "rvc_imports")
    os.makedirs(d, exist_ok=True)
    return d


def _active_path(model_id: str) -> str:
    return os.path.join(root(model_id), "active.json")


def active(model_id: str) -> Optional[str]:
    try:
        with open(_active_path(model_id)) as f:
            a = json.load(f).get("id")
    except Exception:
        return None
    if a and os.path.exists(os.path.join(root(model_id), a, "model.pth")):
        return a
    return None


def override(info: dict) -> dict:
    """The model info to use for a built-in singer: the active import, or the original."""
    try:
        a = active(info["id"])
    except Exception:
        return info
    if not a:
        return info
    d = os.path.join("rvc_imports", a)
    meta = _meta(info["id"], a)
    has_index = os.path.exists(os.path.join(info["dir"], d, "model.index"))
    return dict(info, pth=os.path.join(d, "model.pth"), index=os.path.join(d, "model.index"),
                default_index_rate=0.5 if has_index else 0.0, rvc_import=a,
                rvc_import_name=meta.get("name", a))


def _meta(model_id: str, mid: str) -> dict:
    try:
        with open(os.path.join(root(model_id), mid, "meta.json")) as f:
            return json.load(f)
    except Exception:
        return {}


def list_models(model_id: str) -> dict:
    info = _builtin(model_id)
    out = []
    for mid in sorted(os.listdir(root(model_id))):
        d = os.path.join(root(model_id), mid)
        if not os.path.isdir(d) or not os.path.exists(os.path.join(d, "model.pth")):
            continue
        m = _meta(model_id, mid)
        out.append({"id": mid, "name": m.get("name", mid), "source": m.get("source", ""),
                    "sr": m.get("sr"), "version": m.get("version"), "has_index": os.path.exists(os.path.join(d, "model.index")),
                    "size_mb": round(os.path.getsize(os.path.join(d, "model.pth")) / 1e6, 1), "added_at": m.get("added_at")})
    out.sort(key=lambda m: m.get("added_at") or 0)
    return {"model_id": model_id, "name": info["name"], "active": active(model_id) or "original", "models": out}


def set_active(model_id: str, mid: str) -> dict:
    import audio_processor
    if mid != "original" and not os.path.exists(os.path.join(root(model_id), mid, "model.pth")):
        raise KeyError(mid)
    with open(_active_path(model_id), "w") as f:
        json.dump({"id": None if mid == "original" else mid}, f)
    try:
        audio_processor.unload_vc_cache()
    except Exception:
        pass
    return list_models(model_id)


def delete(model_id: str, mid: str) -> dict:
    if not re.fullmatch(r"[a-z0-9_-]+", mid or ""):
        raise KeyError(mid)
    if active(model_id) == mid:
        set_active(model_id, "original")
    shutil.rmtree(os.path.join(root(model_id), mid), ignore_errors=True)
    return list_models(model_id)


# ---------------------------------------------------------------------------
# checking and installing files
# ---------------------------------------------------------------------------

def _check_pth(path: str) -> dict:
    """Plain RVC inference weights? Returns {sr, version, f0}; raises ValueError otherwise."""
    import torch
    if os.path.getsize(path) > MAX_MODEL_FILE:
        raise ValueError("this is a training checkpoint (G_/D_ file), not a voice model")
    try:
        ck = torch.load(path, map_location="cpu", weights_only=True)
    except Exception as e:
        raise ValueError(f"not a plain weights file ({str(e)[:120]})")
    if not isinstance(ck, dict) or "weight" not in ck or "config" not in ck:
        raise ValueError("not an RVC voice model (no 'weight' / 'config')")
    return {"sr": ck.get("sr") or (f"{int(ck['config'][-1]) // 1000}k" if ck.get("config") else None),
            "version": ck.get("version", "v1"), "f0": int(ck.get("f0", 1))}


def _slug(name: str, model_id: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", (name or "model").lower()).strip("-")[:40] or "model"
    slug, n = base, 2
    while os.path.exists(os.path.join(root(model_id), slug)):
        slug, n = f"{base}-{n}", n + 1
    return slug


def _base(f: str) -> str:
    """File name without the "NN_" prefix added when files are extracted."""
    return re.sub(r"^\d\d_", "", os.path.basename(f))


def _pick_all(files: List[str], singer: str) -> tuple:
    """Voice-model .pth files, best first (training checkpoints skipped; the singer's name preferred), and the .index files."""
    words = [w for w in re.split(r"\W+", singer.lower()) if len(w) > 2]
    pths = [f for f in files if f.lower().endswith(".pth")
            and not re.match(r"^(g|d|f0g|f0d)[_\d]", _base(f).lower())]
    idxs = [f for f in files if f.lower().endswith(".index")]

    def score(f):
        b = _base(f).lower()
        return (sum(w in b for w in words), "added" in b)
    pths.sort(key=score, reverse=True)
    if not pths:
        raise ValueError("no voice model (.pth) found")
    idxs.sort(key=lambda f: ("added" in _base(f).lower(), score(f)), reverse=True)
    return pths, idxs


def _pick(files: List[str], singer: str) -> tuple:
    pths, idxs = _pick_all(files, singer)
    return pths[0], (idxs[0] if idxs else None)


def _install_best(model_id: str, files: List[str], singer: str, name: str, source: str) -> dict:
    """Install the first .pth that is a real voice model."""
    pths, idxs = _pick_all(files, singer)
    errors = []
    for pth in pths:
        try:
            _check_pth(pth)
        except ValueError as e:
            errors.append(f"{_base(pth)}: {e}")
            continue
        return _install(model_id, pth, idxs[0] if idxs else None,
                        name or os.path.splitext(_base(pth))[0] or "Imported model", source)
    raise ValueError("no usable voice model: " + "; ".join(errors)[:400])


def _install(model_id: str, pth: str, index: Optional[str], name: str, source: str) -> dict:
    info = _check_pth(pth)
    if info["f0"] != 1:
        raise ValueError("this model was trained without pitch (f0 = 0); it can't sing")
    mid = _slug(name, model_id)
    d = os.path.join(root(model_id), mid)
    os.makedirs(d)
    shutil.copy(pth, os.path.join(d, "model.pth"))
    if index:
        shutil.copy(index, os.path.join(d, "model.index"))
    with open(os.path.join(d, "meta.json"), "w") as f:
        json.dump({"name": name or mid, "source": source, "added_at": time.time(), **info}, f, indent=2)
    return {"id": mid, **info}


def _download(url: str, dest: str):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        total = 0
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_DOWNLOAD:
                raise ValueError("the download is too large")
            f.write(chunk)


def _unzip(path: str, out: str) -> List[str]:
    """Extract only .pth / .index files, flattened (no paths from the archive are trusted)."""
    got = []
    with zipfile.ZipFile(path) as z:
        for m in z.infolist():
            low = m.filename.lower()
            if m.is_dir() or not low.endswith((".pth", ".index")):
                continue
            target = os.path.join(out, f"{len(got):02d}_{os.path.basename(m.filename)}")
            with z.open(m) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            got.append(target)
    return got


def _hf_files(repo: str, sub: str, work: str, singer: str) -> List[str]:
    """Download the voice model and index from a Hugging Face model repo (optionally one folder of it)."""
    names = []
    try:
        from huggingface_hub import list_repo_files
        names = list_repo_files(repo)
    except Exception as e:
        raise ValueError(f"could not open the Hugging Face repo {repo} ({str(e)[:120]})")
    names = [n for n in names if not sub or n.startswith(sub.rstrip("/") + "/")]
    zips = [n for n in names if n.lower().endswith(".zip")]
    cand = [n for n in names if n.lower().endswith((".pth", ".index"))]
    local = []
    if cand:
        pths, idxs = _pick_all(cand, singer)
        for n in pths[:3] + idxs[:1]:
            dest = os.path.join(work, os.path.basename(n))
            _download(f"https://huggingface.co/{repo}/resolve/main/{urllib.parse.quote(n)}", dest)
            local.append(dest)
        return local
    if zips:
        zips.sort(key=lambda n: sum(w in n.lower() for w in re.split(r"\W+", singer.lower()) if len(w) > 2), reverse=True)
        dest = os.path.join(work, "model.zip")
        _download(f"https://huggingface.co/{repo}/resolve/main/{urllib.parse.quote(zips[0])}", dest)
        return _unzip(dest, work)
    raise ValueError("no .pth, .index or .zip files in that repo")


def import_url(model_id: str, url: str, name: str = "") -> dict:
    singer = _builtin(model_id)["name"]
    url = (url or "").strip()
    if not url.startswith("http"):
        raise ValueError("paste a full link (https://...)")
    work = tempfile.mkdtemp(prefix="rvc_import_")
    try:
        u = urllib.parse.urlparse(url)
        parts = [p for p in u.path.split("/") if p]
        if u.netloc.endswith("huggingface.co") and len(parts) >= 2 and "resolve" not in parts and "blob" not in parts:
            repo = "/".join(parts[:2])
            sub = "/".join(parts[4:]) if len(parts) > 4 and parts[2] == "tree" else ""
            files = _hf_files(repo, sub, work, singer)
        else:
            if u.netloc.endswith("huggingface.co") and "blob" in parts:
                url = url.replace("/blob/", "/resolve/", 1)
            fname = os.path.basename(u.path) or "download"
            dest = os.path.join(work, fname)
            _download(url, dest)
            if dest.lower().endswith((".pth", ".index")):
                files = [dest]
            elif zipfile.is_zipfile(dest):
                files = _unzip(dest, work)
            else:
                raise ValueError("that link is a web page, not a file. Download the model's zip and upload it here instead")
        return _install_best(model_id, files, singer, name, source=url)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def import_files(model_id: str, saved: List[tuple], name: str = "") -> dict:
    """saved: [(local path, original filename)] — a .zip, or a .pth with an optional .index."""
    singer = _builtin(model_id)["name"]
    work = tempfile.mkdtemp(prefix="rvc_import_")
    try:
        files = []
        for path, fname in saved:
            low = (fname or "").lower()
            # .pth files are zip archives themselves, so the name decides, not zipfile.is_zipfile
            if low.endswith((".pth", ".index")):
                dest = os.path.join(work, f"{len(files):02d}_{os.path.basename(fname)}")
                shutil.copy(path, dest)
                files.append(dest)
            elif low.endswith(".zip") or zipfile.is_zipfile(path):
                files += _unzip(path, work)
        return _install_best(model_id, files, singer, name, source="upload")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def remove_titan_leftovers(models_root: str):
    """TITAN training was removed: free the space its files used on the server."""
    try:
        for name in os.listdir(models_root):
            d = os.path.join(models_root, name, "rvc_titan")
            if os.path.isdir(d):
                shutil.rmtree(d, ignore_errors=True)
                logger.info(f"Removed old TITAN files in {d}")
    except Exception as e:
        logger.warning(f"TITAN cleanup skipped: {e}")
