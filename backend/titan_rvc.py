"""
TITAN RVC: train a smoother RVC v2 model for a singer from the clips already prepared for
Seed-VC training (seedvc_training/clips), starting from the TITAN pretrain.

Why: the downloaded singer models are trained briefly on noisy audio, so high and soft notes
crack. A 48 kHz model fine-tuned from TITAN on the same clean clips Seed-VC learned from is
smoother and airier, and keeps the singer's likeness.

The finished model goes to <voice dir>/rvc_titan/ (model.pth + model.index). From then on
voices.resolve_model() hands it out instead of the original RVC model, and RVC becomes the
voice's main engine. Training saves every SAVE_EVERY steps and continues after a restart.
"""

import glob
import json
import logging
import os
import threading
import time
from typing import Optional

logger = logging.getLogger(__name__)

SAMPLE_RATE = 48000
SAVE_EVERY = 500
BATCH_PER_GPU = 6                           # windows of 0.36 s at 48 kHz per T4 (16 GB)
PRESETS = {"standard": 60, "best": 100}     # passes over the clips (epochs); TITAN converges fast
MIN_STEPS, MAX_STEPS = 3000, 20000

_LOCK = threading.Lock()
_JOB = {"voice": None, "stop": False}


def _info(model_id: str) -> dict:
    import audio_processor
    info = audio_processor.resolve_model_info(model_id)
    if info["id"] != model_id:
        raise KeyError(model_id)
    return info


def titan_dir(info: dict) -> str:
    return os.path.join(info["dir"], "rvc_titan")


def installed(info: dict) -> bool:
    d = titan_dir(info)
    return os.path.exists(os.path.join(d, "model.pth")) and os.path.exists(os.path.join(d, "model.index"))


def _status_path(info: dict) -> str:
    os.makedirs(titan_dir(info), exist_ok=True)
    return os.path.join(titan_dir(info), "status.json")


def read_status(info: dict) -> dict:
    try:
        with open(_status_path(info)) as f:
            return json.load(f)
    except Exception:
        return {}


def _set(info: dict, **changes) -> dict:
    with _LOCK:
        st = read_status(info)
        st.update(changes)
        st["updated_at"] = time.time()
        tmp = _status_path(info) + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=2)
        os.replace(tmp, _status_path(info))
        return st


def _gpus() -> int:
    try:
        import torch
        return torch.cuda.device_count() if torch.cuda.is_available() else 0
    except Exception:
        return 0


def _log(info: dict, line: str):
    try:
        with open(os.path.join(titan_dir(info), "train.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + line.rstrip() + "\n")
    except Exception:
        pass


def _log_tail(info: dict, n: int = 30) -> list:
    try:
        with open(os.path.join(titan_dir(info), "train.log"), encoding="utf-8", errors="replace") as f:
            return [l.rstrip() for l in f.readlines()[-n:]]
    except Exception:
        return []


def _clips(info: dict) -> list:
    return sorted(glob.glob(os.path.join(info["dir"], "seedvc_training", "clips", "*.wav")))


def _ckpt(info: dict) -> str:
    return os.path.join(titan_dir(info), "_train_state.pth")


def status(model_id: str) -> dict:
    info = _info(model_id)
    st = read_status(info)
    running = _JOB["voice"] == model_id
    if not running and st.get("state") in ("preparing", "training"):
        st = _set(info, state="stopped",
                  message="ReCover restarted while training. Press Continue: it resumes from the last saved step.")
    clips = _clips(info)
    saved = 0
    if os.path.exists(_ckpt(info)):
        saved = int(st.get("saved_step") or 0)
    return {
        **st,
        "model_id": model_id,
        "name": info["name"],
        "running": running,
        "installed": installed(info),
        "clips": len(clips),
        "saved_step": saved,
        "gpu_count": _gpus(),
        "enabled": not os.path.exists(os.path.join(titan_dir(info), ".off")),
        "log_tail": _log_tail(info),
    }


def _fmt(seconds: float) -> str:
    seconds = int(max(0, seconds))
    h, m = seconds // 3600, (seconds % 3600) // 60
    return f"{h} h {m} min" if h else f"{m} min"


def _work(model_id: str, preset: str):
    import voice_training
    import audio_processor
    info = _info(model_id)
    try:
        clips = _clips(info)
        if not clips:
            raise RuntimeError("No training clips yet. Add songs in Train Seed-VC first (they are prepared there).")
        _log(info, f"Start ({preset}): {len(clips)} clips")
        _set(info, state="preparing", message=f"Slicing {len(clips)} clips at 48 kHz...", progress=1)
        slices = voice_training.preprocess(clips, sr=SAMPLE_RATE)
        minutes = sum(len(c) for c in slices) / SAMPLE_RATE / 60
        epochs = PRESETS.get(preset, PRESETS["standard"])
        gpus = max(1, _gpus())
        batch = BATCH_PER_GPU * gpus
        steps = int(min(MAX_STEPS, max(MIN_STEPS, epochs * len(slices) / batch)))
        _log(info, f"{len(slices)} slices ({minutes:.0f} min), {steps} steps, batch {batch} on {gpus} GPU(s)")
        _set(info, message=f"Reading voice features of {len(slices)} slices ({minutes:.0f} min)...", progress=3,
             total_steps=steps, minutes=round(minutes, 1), preset=preset)
        items = voice_training.extract_features(
            slices, sr=SAMPLE_RATE,
            progress=lambda p: _set(info, progress=round(3 + 9 * p, 1)) if int(p * 100) % 5 == 0 else None)
        del slices
        audio_processor.clear_memory()
        try:
            voice_training.build_index(items, os.path.join(titan_dir(info), "model.index.early"))
        except Exception as e_ix:
            _log(info, f"Early index skipped: {e_ix}")

        last = {"t": 0.0}

        def on_progress(p, inf):
            if not last.get("told"):
                last["told"] = True
                pre = inf.get("pretrain")
                _log(info, "Starting model: " + ("TITAN" if pre == "titan" else "RVC v2 (TITAN could not be loaded)"
                                                 if pre == "rvc" else "none") +
                     (f", continuing from step {inf['resumed_from']}" if inf.get("resumed_from") else ""))
                _set(info, pretrain=pre)
            if inf["step"] % 500 == 0 and last.get("logged") != inf["step"]:
                last["logged"] = inf["step"]
                _log(info, f"step {inf['step']}/{steps}, mel loss {inf['loss_mel']:.2f}")
            now = time.time()
            if now - last["t"] < 5 and inf["step"] != steps:
                return
            last["t"] = now
            done_now = max(1, inf.get("steps_this_run", 1))
            per_step = inf["elapsed"] / done_now
            left = (steps - inf["step"]) * per_step
            _set(info, state="training", progress=round(12 + 85 * p, 1), step=inf["step"],
                 saved_step=(inf["step"] // SAVE_EVERY) * SAVE_EVERY, eta_seconds=int(left),
                 message=f"Training step {inf['step']}/{steps}{' on both GPUs' if gpus > 1 else ''} · about {_fmt(left)} left")

        _set(info, state="training", message="Starting training (downloading TITAN the first time)...", progress=12)
        net_g, cfg = voice_training.train(
            items, steps=steps, batch_size=batch, sample_rate=SAMPLE_RATE, pretrain="titan",
            ckpt_path=_ckpt(info), save_every=SAVE_EVERY, progress=on_progress,
            should_stop=lambda: _JOB["stop"], multi_gpu=gpus > 1)
        _set(info, message="Saving the model and building its index...", progress=98)
        d = titan_dir(info)
        voice_training.export_checkpoint(net_g, cfg, os.path.join(d, "model.pth"), f"{info['name']} (TITAN)")
        voice_training.build_index(items, os.path.join(d, "model.index"))
        pretrain = getattr(net_g, "pretrain", None)
        _set(info, using_step=None)
        try:
            os.remove(os.path.join(d, "model.index.early"))
        except Exception:
            pass
        _log(info, f"Done ({'TITAN' if pretrain == 'titan' else 'RVC v2'} pretrain)")
        del net_g, items
        try:
            os.remove(_ckpt(info))
        except Exception:
            pass
        _set(info, state="done", progress=100, step=steps, saved_step=steps, pretrain=pretrain,
             message=f"Done. {info['name']} now sings with the new {'TITAN ' if pretrain == 'titan' else ''}RVC model.")
    except voice_training.TrainingStopped as e:
        _log(info, f"Stopped at step {e.step}")
        _set(info, state="stopped", saved_step=e.step, message=f"Stopped at step {e.step}. Press Continue to resume.")
    except Exception as e:
        import traceback
        logger.error(f"TITAN training failed: {e}", exc_info=True)
        _log(info, "ERROR: " + "".join(traceback.format_exception_only(type(e), e)).strip())
        for line in traceback.format_exc().splitlines()[-12:]:
            _log(info, "  " + line)
        msg = str(e) or type(e).__name__
        if "out of memory" in msg.lower():
            msg = "The GPU ran out of memory. Stop anything else using the GPU (a render or Seed-VC training) and press Continue."
        _set(info, state="error", message=msg)
    finally:
        _JOB.update(voice=None, stop=False)
        try:
            audio_processor.clear_memory()
        except Exception:
            pass


def start(model_id: str, preset: str = "standard", restart: bool = False) -> dict:
    info = _info(model_id)
    if _JOB["voice"]:
        raise RuntimeError("A TITAN training is already running.")
    if restart:
        try:
            os.remove(_ckpt(info))
        except Exception:
            pass
    _JOB.update(voice=model_id, stop=False)
    _set(info, state="preparing", message="Starting...", progress=0, error=None)
    threading.Thread(target=_work, args=(model_id, preset if preset in PRESETS else "standard"), daemon=True).start()
    return status(model_id)


def use_now(model_id: str) -> dict:
    """
    Make a usable model from the last saved training step (every 500 steps), without waiting for
    the end. Training (if running) carries on; when it finishes, the final model replaces this one.
    """
    import shutil
    import audio_processor
    import voice_training
    info = _info(model_id)
    if not os.path.exists(_ckpt(info)):
        raise RuntimeError("No saved training step yet (the first one is saved at step 500).")
    d = titan_dir(info)
    tmp = os.path.join(d, "model.pth.tmp")
    step = voice_training.export_from_state(_ckpt(info), SAMPLE_RATE, tmp, f"{info['name']} (TITAN step)")
    idx = os.path.join(d, "model.index")
    if not os.path.exists(idx):
        early = idx + ".early"
        orig = audio_processor.AVAILABLE_MODELS.get(model_id)
        if os.path.exists(early):
            shutil.copy(early, idx)
        elif orig and os.path.exists(os.path.join(orig["dir"], orig["index"])):
            shutil.copy(os.path.join(orig["dir"], orig["index"]), idx)    # same feature space (HuBERT v2)
        else:
            os.remove(tmp)
            raise RuntimeError("No index to pair with the model yet.")
    os.replace(tmp, os.path.join(d, "model.pth"))
    try:
        audio_processor.unload_vc_cache()       # the next render loads the new file
    except Exception:
        pass
    _log(info, f"Using the model from step {step}")
    _set(info, using_step=step)
    return status(model_id)


def set_enabled(model_id: str, on: bool) -> dict:
    """Switch between the TITAN model and the voice's original RVC model (to compare them)."""
    import audio_processor
    info = _info(model_id)
    flag = os.path.join(titan_dir(info), ".off")
    if on:
        if os.path.exists(flag):
            os.remove(flag)
    else:
        open(flag, "w").close()
    try:
        audio_processor.unload_vc_cache()
    except Exception:
        pass
    _log(info, "TITAN model switched " + ("on" if on else "off (original RVC model)"))
    return status(model_id)


def stop(model_id: str) -> bool:
    if _JOB["voice"] != model_id:
        return False
    _JOB["stop"] = True
    return True
