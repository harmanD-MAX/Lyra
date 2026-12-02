"""
Lyra studio pipeline.

Two modes share one engine:

    convert   A song (file / YouTube / Spotify) is separated and its lead
              vocal re-sung by a target voice (a singer or a personal model).

    my_voice  You sing. Your take is cleaned, optionally time-aligned and
              pitch-aligned to a guide (the original song), pitch-corrected
              musically, then rendered in the target you choose:
                - "raw"       your own voice (WORLD re-synthesis, no model)
                - <personal>  your own trained voice model (best "keep my voice")
                - <singer>    Arijit / Sonu / KK

All pitch work happens once on the F0 curve (melody.py). Every job exports
24-bit stems, a MIDI file of the final melody and key/BPM analysis.
"""

import json
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field, asdict
from typing import Callable, Optional

import numpy as np
import soundfile as sf

import audio_processor
import engines
import melody
import resources
import separation

logger = logging.getLogger(__name__)

HARMONY_DEGREES = {"none": 0, "third_above": 2, "third_below": -2, "fifth_above": 4, "sixth_below": -3}


@dataclass
class JobParams:
    mode: str = "convert"                  # convert | my_voice
    source_type: str = "file"              # file | youtube | spotify
    file_path: Optional[str] = None
    url: Optional[str] = None
    model_name: str = "arijit_singh"       # singer id, personal voice id, or "raw"
    engine: str = "auto"                   # auto | rvc | seedvc (see engines.py)
    pitch_shift: int = 0
    f0_method: str = "rmvpe"
    index_rate: Optional[float] = None
    protect: float = 0.33
    style_strength: float = 1.0
    has_music: bool = True
    split_backing: bool = True
    dereverb: bool = True
    # melody engine
    pitch_mode: str = "auto"               # auto | scale | guide | off
    key: str = "auto"
    correction_strength: Optional[float] = None
    retune_ms: float = 40.0
    steadiness: float = 0.5
    vibrato: float = 0.0
    harmony: str = "none"
    autotune: bool = True                  # soulful autotune on the converted vocal (player button toggles it)
    # guide (my_voice)
    guide_source_type: Optional[str] = None  # file | youtube | spotify
    guide_file_path: Optional[str] = None
    guide_url: Optional[str] = None
    align_timing: bool = True
    # mix
    vocal_gain_db: float = 0.0
    inst_gain_db: float = 0.0
    reverb_amount: float = 0.0
    echo_amount: float = 0.0
    warmth: float = 0.55
    clarity: float = 0.85
    master_reference: Optional[str] = None  # a finished song to match when mastering (optional)
    # engine "ace": ACE-Step 1.5 sings a new version of the song in the trained voice
    ace_strength: float = 0.7             # how closely it follows the uploaded song (0.3..1)
    ace_lyrics: str = ""                  # lyrics; empty = read from the song

    def to_dict(self):
        return asdict(self)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def download_link(kind: str, url: str, work_dir: str, progress: Callable) -> dict:
    """
    Get a song from a Spotify or YouTube link. When the Lyra download helper runs on
    the user's computer, it downloads there (YouTube blocks cloud servers, not homes);
    otherwise the server downloads it itself.
    """
    import helper_bridge
    if not helper_bridge.BRIDGE.is_online():
        if kind == "spotify":
            return audio_processor.download_spotify_audio(url, work_dir, progress_cb=progress)
        return audio_processor.download_youtube_audio(url, work_dir, progress_cb=progress)

    meta = {}
    if kind == "spotify":
        progress(8, "Looking up the Spotify track...")
        meta = audio_processor.resolve_spotify_track_info(url)
        payload = {"kind": "song", "title": meta["title"], "artist": meta.get("artist", ""),
                   "duration": meta.get("duration", 0)}
    else:
        payload = {"kind": "url", "url": url}
    progress(10, "Downloading on your computer (Lyra helper)...")
    try:
        got = helper_bridge.BRIDGE.request(payload, work_dir, progress)
    except helper_bridge.HelperError as e:
        raise RuntimeError(str(e))
    m = got["meta"]
    title = (f"{meta.get('artist')} - {meta['title']}" if meta.get("artist") else meta.get("title")) or m.get("title") or "Song"
    progress(25, f"Got '{title[:35]}' from your computer")
    return {"audio_path": got["path"], "title": title,
            "thumbnail": meta.get("thumbnail") or m.get("thumbnail") or "",
            "duration": meta.get("duration") or m.get("duration") or 0,
            "uploader": meta.get("artist") or m.get("uploader") or ""}


def ingest(source_type: str, file_path: Optional[str], url: Optional[str], work_dir: str,
           name: str, progress: Callable) -> dict:
    """Bring any source to a 44.1 kHz stereo WAV. Returns {"audio_path", meta...}."""
    os.makedirs(work_dir, exist_ok=True)
    if source_type == "spotify" or (url and ("spotify.com" in url or url.startswith("spotify:"))):
        res = download_link("spotify", url, work_dir, progress)
    elif source_type == "youtube":
        res = download_link("youtube", url, work_dir, progress)
    else:
        out = os.path.join(work_dir, f"{name}.wav")
        try:
            subprocess.run(["ffmpeg", "-y", "-i", file_path, "-ar", "44100", "-ac", "2", out],
                           capture_output=True, check=True)
        except Exception as e:
            raise RuntimeError(f"Failed to decode uploaded audio with FFmpeg: {e}")
        if not os.path.exists(out) or os.path.getsize(out) < 100:
            raise RuntimeError("Converted audio file is empty or missing.")
        res = {"audio_path": out, "title": os.path.basename(file_path or name), "thumbnail": "", "duration": 0, "uploader": ""}
        try:
            os.remove(file_path)
        except Exception:
            pass
        return res
    # Normalise downloaded audio to the same format
    std = os.path.join(work_dir, f"{name}.wav")
    if os.path.abspath(res["audio_path"]) != os.path.abspath(std):
        subprocess.run(["ffmpeg", "-y", "-i", res["audio_path"], "-ar", "44100", "-ac", "2", std],
                       capture_output=True, check=True)
        res["audio_path"] = std
    return res


def save_master_reference(src_path: str, job_dir: str) -> Optional[str]:
    """Keep a reference song beside the job (44.1 kHz stereo) so every remix masters to it."""
    dest = os.path.join(job_dir, audio_processor.MASTER_REFERENCE_NAME)
    try:
        subprocess.run(["ffmpeg", "-y", "-i", src_path, "-ar", "44100", "-ac", "2", dest],
                       capture_output=True, check=True)
        return dest
    except Exception as e:
        logger.warning(f"Could not read the mastering reference song: {e}")
        return None


def _mono(path: str):
    y, sr = sf.read(path, always_2d=True)
    return y.mean(axis=1).astype(np.float32), sr


def _write_stereo(path: str, y: np.ndarray, sr: int):
    y = np.asarray(y, dtype=np.float32)
    if y.ndim == 1:
        y = np.column_stack([y, y])
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    if peak > 0.99:
        y = y / peak * 0.98
    sf.write(path, y, sr, subtype="PCM_24")


def _resolve_key(params: JobParams, reference_audio: Optional[str]) -> tuple:
    """Returns (key_tuple_or_None, analysis dict)."""
    analysis = {}
    forced = melody.parse_key(params.key)
    if reference_audio and os.path.exists(reference_audio):
        try:
            y, sr = _mono(reference_audio)
            tonic, mode, conf = melody.detect_key_from_audio(y, sr)
            analysis.update(detected_key=melody.key_name(tonic, mode), key_confidence=round(conf, 3),
                            bpm=melody.detect_tempo(y, sr))
            if forced is None and conf > 0.45:
                forced = (tonic, mode)
        except Exception as e:
            logger.warning(f"Key/tempo analysis failed: {e}")
    if forced is not None:
        analysis["key"] = melody.key_name(*forced)
    return forced, analysis


def _mix_harmony(lead_path: str, harmony_path: str, out_path: str, gain: float = 0.45) -> str:
    lead, sr = sf.read(lead_path, always_2d=True)
    harm, sr_h = sf.read(harmony_path, always_2d=True)
    if sr_h != sr:
        import librosa
        harm = librosa.resample(harm.T, orig_sr=sr_h, target_sr=sr).T
    n = min(len(lead), len(harm))
    lead = lead[:n].mean(axis=1)
    harm = harm[:n].mean(axis=1)
    # Slight stereo spread so the harmony sits beside the lead
    left = lead + gain * harm * 0.8
    right = lead + gain * harm * 1.2
    _write_stereo(out_path, np.column_stack([left, right]), sr)
    return out_path


def _splice(base_path: str, patch_path: str, start: float, end: float, out_path: str, fade: float = 0.03):
    base, sr = sf.read(base_path, always_2d=True)
    patch, sr_p = sf.read(patch_path, always_2d=True)
    if sr_p != sr:
        import librosa
        patch = librosa.resample(patch.T, orig_sr=sr_p, target_sr=sr).T
    if patch.shape[1] != base.shape[1]:
        patch = np.repeat(patch.mean(axis=1, keepdims=True), base.shape[1], axis=1)
    s = int(start * sr)
    e = min(int(end * sr), len(base), s + len(patch))
    seg = patch[: e - s]
    f = min(int(fade * sr), (e - s) // 2)
    ramp = np.ones(e - s)
    if f > 0:
        ramp[:f] = np.linspace(0, 1, f)
        ramp[-f:] = np.linspace(1, 0, f)
    out = base.copy()
    out[s:e] = base[s:e] * (1 - ramp[:, None]) + seg * ramp[:, None]
    sf.write(out_path, out, sr, subtype="PCM_24")
    return out_path


def export_stems(job_dir: str, stems: dict) -> dict:
    """Copy stems into job_dir/stems with DAW-friendly names; returns name->filename."""
    out_dir = os.path.join(job_dir, "stems")
    os.makedirs(out_dir, exist_ok=True)
    out = {}
    for name, path in stems.items():
        if path and os.path.exists(path):
            dest = os.path.join(out_dir, f"{name}.wav")
            if os.path.abspath(path) != os.path.abspath(dest):
                if os.path.exists(dest):
                    os.remove(dest)
                try:
                    os.link(path, dest)  # same bytes on disk, no extra space
                except OSError:
                    shutil.copyfile(path, dest)
            out[name] = f"{name}.wav"
    return out


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------

def _correct_curve(f0: np.ndarray, fps: float, pitch_options: Optional[dict], key, strength: float,
                   guide_f0: Optional[np.ndarray], shift: int = 0, harmony_degrees: int = 0,
                   retune_ms: float = 40.0, vibrato: float = 0.0) -> np.ndarray:
    """Apply the melody engine (scale / guide correction, harmony) to an F0 curve."""
    f0_out = np.asarray(f0, dtype=np.float64) * (2 ** (shift / 12.0))
    if pitch_options:
        if guide_f0 is not None:
            g = np.asarray(guide_f0, dtype=np.float64) * (2 ** (shift / 12.0))
            g = np.pad(g, (0, max(0, len(f0_out) - len(g))))[: len(f0_out)]
            f0_out = melody.align_to_guide(f0_out, g, fps=fps, strength=strength, key=key,
                                           use_dtw=pitch_options.get("guide_dtw", False), retune_ms=retune_ms)
        else:
            f0_out = melody.correct_pitch(f0_out, fps=fps, key=key, strength=strength, retune_ms=retune_ms,
                                          steadiness=pitch_options.get("steadiness", 0.5), vibrato=vibrato)
    if harmony_degrees:
        f0_out = melody.harmony_f0(f0_out, fps=fps, key=key, degrees=harmony_degrees)
    return f0_out


def _world_retune(src: str, out: str, pitch_options: Optional[dict], key, strength: float,
                  guide_lead: Optional[str], shift: int, harmony_degrees: int = 0,
                  retune_ms: float = 40.0, vibrato: float = 0.0, progress=None) -> dict:
    """Correct the melody of `src` and re-synthesize it in the same voice (WORLD). Used by "raw" only."""
    import voice_enhance
    guide_f0 = None
    if pitch_options and pitch_options.get("mode") == "guide" and guide_lead:
        gy, gsr = _mono(guide_lead)
        guide_f0 = voice_enhance.analyse_f0(gy, gsr)

    def correct(f0_in, fps_in):
        return _correct_curve(f0_in, fps_in, pitch_options, key, strength, guide_f0, shift,
                              harmony_degrees, retune_ms, vibrato)

    return voice_enhance.retune_world(src, out, correct, progress_cb=progress)


def _seedvc_melody(source: str, pitch_options: Optional[dict], key, strength: float,
                   guide_lead: Optional[str], harmony_degrees: int, p: "JobParams", progress=None) -> tuple:
    """
    The melody Seed-VC will sing: RMVPE read of the dry lead, cleaned of tracker
    errors (melody.clean_f0), then the user's pitch settings (scale / guide /
    harmony) applied on the curve. No audio is re-synthesized here, so Seed-VC
    hears the untouched vocal. Returns (f0_hz, fps), unshifted.
    """
    import voice_enhance
    if progress:
        progress(66, "Reading the melody (RMVPE) and cleaning pitch-tracker errors...")
    y, sr = _mono(source)
    f0, fps = voice_enhance.analyse_f0_rmvpe(y, sr)
    f0 = melody.clean_f0(f0, fps)
    guide_f0 = None
    if pitch_options and pitch_options.get("mode") == "guide" and guide_lead:
        gy, gsr = _mono(guide_lead)
        g, gfps = voice_enhance.analyse_f0_rmvpe(gy, gsr)
        guide_f0 = melody.clean_f0(g, gfps)
        if gfps != fps:
            t = np.arange(len(f0)) / fps
            guide_f0 = np.interp(t, np.arange(len(guide_f0)) / gfps, guide_f0)
    if pitch_options or harmony_degrees:
        f0 = _correct_curve(f0, fps, pitch_options, key, strength, guide_f0, 0, harmony_degrees,
                            p.retune_ms, p.vibrato)
    return np.asarray(f0, dtype=np.float64), float(fps)


UNTUNED_LEAD = "converted_vocals_untuned.wav"
TUNED_LEAD_CACHE = "converted_vocals_tuned.wav"


def _final_tune(vocal_path: str, key, progress=None) -> Optional[dict]:
    """Autotune the converted vocal in place. Returns {f0, fps} or None on failure."""
    import voice_enhance
    tmp = vocal_path.replace(".wav", "_final_tune.wav")
    try:
        r = voice_enhance.polish_output_pitch(vocal_path, tmp, key=key, progress_cb=progress)
        os.replace(tmp, vocal_path)
        return r
    except Exception as e:
        logger.warning(f"Autotune skipped: {e}")
        if os.path.exists(tmp):
            os.remove(tmp)
        return None


def set_autotune(job_dir: str, enabled: bool) -> bool:
    """
    Switch autotune on the finished lead vocal. The untuned lead is kept beside it, so
    switching is lossless; the tuned lead is cached so switching back is instant.
    Returns the new state.
    """
    lead = os.path.join(job_dir, "converted_vocals.wav")
    untuned = os.path.join(job_dir, UNTUNED_LEAD)
    cache = os.path.join(job_dir, TUNED_LEAD_CACHE)
    state_path = os.path.join(job_dir, "pipeline_state.json")
    state = {}
    if os.path.exists(state_path):
        with open(state_path) as f:
            state = json.load(f)
    is_on = bool(state.get("autotune", os.path.exists(untuned)))
    if not os.path.exists(lead):
        raise FileNotFoundError("Converted vocal missing")

    if enabled and not is_on:
        if not os.path.exists(untuned):
            shutil.copy2(lead, untuned)  # songs rendered before autotune existed
        if os.path.exists(cache):
            os.replace(cache, lead)
        else:
            shutil.copy2(untuned, lead)
            if _final_tune(lead, tuple(state["key"]) if state.get("key") else None) is None:
                raise RuntimeError("Autotune failed on this vocal")
    elif not enabled and is_on:
        if not os.path.exists(untuned):
            raise FileNotFoundError("The untuned vocal for this song is missing")
        os.replace(lead, cache)
        shutil.copy2(untuned, lead)

    if os.path.exists(state_path):
        state["autotune"] = enabled
        with open(state_path, "w") as f:
            json.dump(state, f, indent=2)
    return enabled


def _render(source: str, out_name: str, job_dir: str, p: "JobParams", model_info: dict, engine: str,
            pitch_options: Optional[dict], key, strength: float, guide_lead: Optional[str],
            harmony_degrees: int = 0, progress=None) -> dict:
    """Render `source` in the target voice with the chosen engine. Returns {path, f0, fps, engine}."""
    out = os.path.join(job_dir, out_name)
    if engine == "seedvc":
        try:
            # Seed-VC sings Lyra's cleaned melody curve directly; the vocal itself is
            # never re-synthesized first (no WORLD pass), so no buzz or tracker errors carry over.
            curve, fps = None, 100.0
            try:
                curve, fps = _seedvc_melody(source, pitch_options, key, strength, guide_lead,
                                            harmony_degrees, p, progress)
            except Exception as e_mel:
                logger.warning(f"Melody curve unavailable ({e_mel}); Seed-VC will read the pitch itself")
                if pitch_options or harmony_degrees:
                    raise
            engines.convert_seedvc(source, model_info, out, semitones=p.pitch_shift,
                                   f0_curve=curve, f0_fps=fps, progress_cb=progress)
            f0 = curve * (2 ** (p.pitch_shift / 12.0)) if curve is not None else None
            return {"path": out, "f0": f0, "fps": fps, "engine": "seedvc"}
        except Exception as e:
            logger.warning(f"Seed-VC render failed, falling back to RVC: {e}")
            if progress:
                progress(74, "Seed-VC unavailable for this render; using RVC v2...")

    opts = dict(pitch_options) if pitch_options else None
    if harmony_degrees:
        opts = dict(opts or {"mode": "off"})
        opts["harmony_degrees"] = harmony_degrees
        opts["key"] = key
    r = audio_processor.convert_voice(
        vocal_path=source, output_dir=job_dir, model_name=p.model_name,
        pitch_shift=p.pitch_shift, f0_method=p.f0_method, index_rate=p.index_rate,
        protect=p.protect, style_strength=p.style_strength, pitch_options=opts,
        output_name=out_name, progress_cb=progress,
    )
    return {"path": r["path"], "f0": r["f0"], "fps": r["fps"], "engine": "rvc" if r["engine"] == "rvc" else r["engine"]}


# ---------------------------------------------------------------------------
# main entry
# ---------------------------------------------------------------------------

def run(job_dir: str, p: JobParams, progress: Callable[[int, str], None]) -> dict:
    os.makedirs(job_dir, exist_ok=True)
    is_raw = p.model_name == "raw"
    model_info = None if is_raw else audio_processor.resolve_model_info(p.model_name)
    target_name = "Your Voice" if is_raw else model_info["name"]

    progress(5, f"Starting Lyra pipeline ({'My Voice' if p.mode == 'my_voice' else 'Convert'} → {target_name})...")
    src = ingest(p.source_type, p.file_path, p.url, job_dir, "input_audio", progress)
    meta = {k: src.get(k, "") for k in ("title", "thumbnail", "duration", "uploader")}
    if p.engine in ("ace", "ace_ai") and not is_raw:
        return _run_ace(job_dir, p, progress, src, meta, target_name)

    # The engine is known before separation: Seed-VC copies everything it hears
    # (reverb, backing harmonies, music bleed), so its input is always fully cleaned.
    planned_engine = None if is_raw else engines.choose_engine(model_info, p.engine)[0]
    full_clean = planned_engine == "seedvc"

    # 1. Separation / cleanup of the main source
    if p.mode == "convert" or p.has_music:
        progress(25, "Separating vocals (RoFormer chain)...")
    else:
        progress(25, "Cleaning your recording (removing room reverb)...")
    sep = separation.separate_pro(
        src["audio_path"], job_dir,
        has_music=p.has_music,
        split_backing=p.split_backing and p.has_music and (full_clean or not resources.LITE),
        dereverb=p.dereverb and (full_clean or not resources.LITE),
        gate_bleed=full_clean and p.has_music,
        progress_cb=progress,
    )
    converter_input = sep["lead_dry_path"]
    accompaniment = sep["accompaniment_path"] or sep["instrumental_path"] or None
    audio_processor.clear_memory()

    # 2. Guide (my_voice): separate the reference song
    guide_lead = None
    if p.mode == "my_voice" and (p.guide_file_path or p.guide_url):
        progress(40, "Preparing the guide song (original melody & backing track)...")
        gdir = os.path.join(job_dir, "guide")
        g_src = ingest(p.guide_source_type or "file", p.guide_file_path, p.guide_url, gdir, "guide_audio", progress)
        g_sep = separation.separate_pro(g_src["audio_path"], gdir, has_music=True,
                                        split_backing=not resources.LITE,
                                        dereverb=not resources.LITE, progress_cb=progress)
        guide_lead = g_sep["lead_dry_path"]
        accompaniment = g_sep["accompaniment_path"] or g_sep["instrumental_path"] or accompaniment
        meta["guide_title"] = g_src.get("title", "")
        audio_processor.clear_memory()

    # 3. Musical analysis (key, tempo) from the backing track when we have one
    key, analysis = _resolve_key(p, accompaniment or sep["instrumental_path"] or None)

    # 4. Timing alignment to the guide
    if guide_lead and p.align_timing:
        progress(52, "Aligning your phrasing to the original's timing...")
        user_y, sr = _mono(converter_input)
        guide_y, sr_g = _mono(guide_lead)
        if sr_g != sr:
            import librosa
            guide_y = librosa.resample(guide_y, orig_sr=sr_g, target_sr=sr)
        aligned = melody.align_timing_to_guide(user_y, guide_y, sr, strength=1.0)
        converter_input = os.path.join(job_dir, "vocals_timing_aligned.wav")
        _write_stereo(converter_input, aligned, sr)

    # 5. Pitch options
    pitch_mode = p.pitch_mode
    if pitch_mode == "auto":
        pitch_mode = "guide" if guide_lead else "scale"
    if p.correction_strength is not None:
        strength = float(p.correction_strength)
    else:
        # A pro recording only needs a touch; your own take gets real correction
        strength = 0.85 if p.mode == "my_voice" else 0.2
    pitch_options = None
    if pitch_mode != "off" and strength > 0.01:
        pitch_options = {
            "mode": pitch_mode,
            "key": key,
            "strength": strength,
            "retune_ms": p.retune_ms,
            "steadiness": p.steadiness if p.mode == "my_voice" else min(p.steadiness, 0.2),
            "vibrato": p.vibrato,
            "guide_audio_path": guide_lead,
            "guide_dtw": bool(guide_lead and not p.align_timing),
        }
    analysis["pitch_mode"] = pitch_mode if pitch_options else "off"
    analysis["correction_strength"] = round(strength, 2) if pitch_options else 0.0

    # 6. Render the lead
    lead_out = os.path.join(job_dir, "converted_vocals.wav")
    if is_raw:
        engine, engine_reason = "world", "keep your own voice"
        r = _world_retune(converter_input, lead_out, pitch_options, key, strength, guide_lead, p.pitch_shift,
                          retune_ms=p.retune_ms, vibrato=p.vibrato, progress=progress)
        f0, fps = r["f0"], r["fps"]
    else:
        engine, engine_reason = engines.choose_engine(model_info, p.engine)  # same choice as planned_engine
        progress(64, f"Voice engine: {engines.ENGINE_LABELS.get(engine, engine)} ({engine_reason})")
        r = _render(converter_input, "converted_vocals.wav", job_dir, p, model_info, engine,
                    pitch_options, key, strength, guide_lead, progress=progress)
        if r["engine"] != engine:
            engine_reason = f"fell back from {engine}"
        f0, fps, engine = r["f0"], r["fps"], r["engine"]

    # autotune the converted vocal output
    autotuned = False
    if not is_raw and p.autotune:
        shutil.copy2(lead_out, os.path.join(job_dir, UNTUNED_LEAD))
        tuned = _final_tune(lead_out, key, progress)
        if tuned is not None:
            f0, fps = tuned["f0"], tuned["fps"]
            autotuned = True
        else:
            os.remove(os.path.join(job_dir, UNTUNED_LEAD))
    analysis["autotune"] = autotuned

    # unload models before mastering to free memory
    try:
        audio_processor.unload_vc_cache()
    except Exception as e_unl:
        logger.warning(f"Unload VC cache notice: {e_unl}")
    audio_processor.clear_memory()

    if f0 is None:
        f0, fps = None, 100.0
    analysis["engine"] = engines.ENGINE_LABELS.get(engine, engine)
    analysis["engine_reason"] = engine_reason

    # 7. Harmony voice
    harmony_path = None
    degrees = HARMONY_DEGREES.get(p.harmony, 0)
    if degrees and not is_raw:
        progress(86, "Singing a harmony line in key...")
        harmony_path = _render(converter_input, "harmony_vocals.wav", job_dir, p, model_info,
                               "seedvc" if engine == "seedvc" else "rvc",
                               pitch_options, key, strength, guide_lead, harmony_degrees=degrees)["path"]

    vocal_for_mix = lead_out
    if harmony_path:
        vocal_for_mix = _mix_harmony(lead_out, harmony_path, os.path.join(job_dir, "vocals_with_harmony.wav"))
    audio_processor.clear_memory()

    # 8. MIDI of the final melody
    midi_file = ""
    if f0 is not None and len(f0):
        try:
            midi_file = melody.export_melody_midi(np.asarray(f0), os.path.join(job_dir, "melody.mid"),
                                                  fps=fps, bpm=analysis.get("bpm", 120.0))
        except Exception as e:
            logger.warning(f"MIDI export failed: {e}")

    # 9. Mix & master
    progress(88, "Mixing and mastering...")
    if p.master_reference and os.path.exists(p.master_reference):
        save_master_reference(p.master_reference, job_dir)
        try:
            os.remove(p.master_reference)  # the job keeps its own copy
        except Exception:
            pass
    try:
        master = audio_processor.master_and_remaster_track(
            vocal_wav=vocal_for_mix, inst_wav=accompaniment, output_dir=job_dir,
            raw_vocal_wav=converter_input, vocal_gain_db=p.vocal_gain_db, inst_gain_db=p.inst_gain_db,
            reverb_amount=p.reverb_amount, echo_amount=p.echo_amount, warmth=p.warmth, clarity=p.clarity,
            apply_autotune=False, progress_cb=progress,
        )
    except Exception as e_master:
        logger.error(f"Mastering fallback triggered: {e_master}", exc_info=True)
        master_mp3 = os.path.join(job_dir, "master_remastered.mp3")
        master_wav = os.path.join(job_dir, "master_remastered.wav")
        if accompaniment and os.path.exists(accompaniment):
            os.system(f"ffmpeg -y -i '{vocal_for_mix}' -i '{accompaniment}' -filter_complex amix=inputs=2:duration=first:dropout_transition=2 '{master_mp3}' > /dev/null 2>&1")
        else:
            os.system(f"ffmpeg -y -i '{vocal_for_mix}' '{master_mp3}' > /dev/null 2>&1")
        master = {
            "master_wav": master_wav,
            "master_mp3": master_mp3,
            "master_clean_wav": master_wav,
            "master_clean_mp3": master_mp3,
            "vocal_wav": vocal_for_mix,
            "raw_vocal_wav": converter_input,
            "inst_wav": accompaniment or ""
        }

    stems = export_stems(job_dir, {
        "lead_vocal_converted": lead_out,
        "harmony_vocal": harmony_path,
        "lead_vocal_original_dry": converter_input,
        "backing_vocals_original": sep["backing_path"],
        "instrumental": sep["instrumental_path"] if p.mode == "convert" else accompaniment,
        "accompaniment": accompaniment,
    })

    state = {
        "params": p.to_dict(),
        "converter_input": converter_input,
        "accompaniment": accompaniment,
        "guide_lead": guide_lead,
        "key": list(key) if key else None,
        "pitch_options": {k: v for k, v in (pitch_options or {}).items() if k != "key"} or None,
        "engine": engine,
        "engine_reason": engine_reason,
        "strength": strength,
        "separation_engine": sep["engine"],
        "autotune": autotuned,
    }
    with open(os.path.join(job_dir, "pipeline_state.json"), "w") as f:
        json.dump(state, f, indent=2)
    with open(os.path.join(job_dir, "analysis.json"), "w") as f:
        json.dump(analysis, f, indent=2)

    return {
        "meta": meta,
        "target_name": target_name,
        "analysis": analysis,
        "stems": stems,
        "midi": bool(midi_file),
        "engine": engine,
        "engine_label": engines.ENGINE_LABELS.get(engine, engine),
        "engine_reason": engine_reason,
        "separation_engine": sep["engine"],
        "autotune": autotuned,
        "master": master,
    }


FEMALE_LEAD_HZ = 300.0  # median sung pitch above this: treated as a female lead


def _ace_lyrics(text: str) -> str:
    """User lyrics for ACE-Step; plain text gets [Verse]/[Chorus] tags at blank lines."""
    text = (text or "").replace("\r", "").strip()
    if not text or "[" in text:
        return text[:4096]
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]
    return "\n\n".join(("[Verse]" if i % 2 == 0 else "[Chorus]") + "\n" + b for i, b in enumerate(blocks))[:4096]


def _median_pitch(path: str) -> Optional[float]:
    """Median pitch (Hz) of the sung parts of a vocal, from a fast 16 kHz YIN pass."""
    try:
        import librosa
        y, sr = librosa.load(path, sr=16000, mono=True, duration=240)
        f0 = librosa.yin(y, fmin=70, fmax=1000, sr=sr, frame_length=1024)
        rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=256)[0][: len(f0)]
        voiced = f0[: len(rms)][rms > max(1e-4, np.percentile(rms, 60))]
        return float(np.median(voiced)) if len(voiced) > 50 else None
    except Exception as e:
        logger.warning(f"Pitch check skipped: {e}")
        return None


def _male_guide(lead_path: str, music_path: Optional[str], job_dir: str) -> str:
    """The song again, with its lead vocal one octave lower (same key) for ACE-Step to follow."""
    import librosa
    y, sr = sf.read(lead_path, dtype="float32", always_2d=True)
    low = np.stack([librosa.effects.pitch_shift(y[:, c], sr=sr, n_steps=-12) for c in range(y.shape[1])], axis=1)
    if music_path:
        m, msr = sf.read(music_path, dtype="float32", always_2d=True)
        if msr != sr:
            m = librosa.resample(m.T, orig_sr=msr, target_sr=sr).T
        if m.shape[1] != low.shape[1]:
            m = np.repeat(m[:, :1], low.shape[1], axis=1)
        n = max(len(m), len(low))
        mix = np.zeros((n, low.shape[1]), dtype=np.float32)
        mix[: len(m)] += m
        mix[: len(low)] += low
        low = mix
    peak = float(np.max(np.abs(low))) or 1.0
    out = os.path.join(job_dir, "ace_guide_male.wav")
    sf.write(out, low / max(1.0, peak / 0.95), sr, subtype="PCM_16")
    return out


def _fit_length(path: str, like: str, out: str):
    """Write `path` padded / trimmed to the length of `like`, so it lines up with the original music."""
    y, sr = sf.read(path, dtype="float32", always_2d=True)
    n = int(round(sf.info(like).duration * sr))
    if len(y) < n:
        y = np.concatenate([y, np.zeros((n - len(y), y.shape[1]), dtype=y.dtype)])
    sf.write(out, y[:n], sr, subtype="PCM_24")


def _run_ace(job_dir: str, p: JobParams, progress: Callable, src: dict, meta: dict, target_name: str) -> dict:
    """
    Engine "ace": ACE-Step 1.5 (cover mode) sings the uploaded song in the singer's trained
    voice LoRA, always as a male voice, from the lyrics the user pasted (no Whisper). Only the
    new vocal is kept: it goes back on the uploaded song's ORIGINAL music. A female lead in the
    upload is moved down an octave first (same key), so ACE-Step hears a male part to follow.
    """
    import ace_voice
    import full_song
    ai_voice = p.engine == "ace_ai"  # ACE-Step's own voice, no trained singer
    voice = None if ai_voice else ace_voice.voice_for_model(p.model_name)
    lora = ace_voice.lora_path(voice) if voice else None
    if ai_voice:
        target_name = "AI"
    elif not lora:
        raise RuntimeError(f"The ACE voice for {target_name} isn't trained yet. Train it first "
                           "(Engine: ACE, then 'Train voice').")
    lyrics = _ace_lyrics(p.ace_lyrics)
    if not lyrics:
        raise RuntimeError("Paste the song's lyrics for the ACE engine (they are required).")

    # 1. original music + lead vocal of the upload
    progress(15, "Separating your song's music and vocal...")
    sep = separation.separate_pro(src["audio_path"], job_dir, has_music=p.has_music, split_backing=False,
                                  dereverb=False, progress_cb=lambda pct, msg: progress(15 + int(pct * 0.15), msg))
    original_music = sep["instrumental_path"] or None
    key, analysis = _resolve_key(p, original_music)
    audio_processor.clear_memory()

    # 2. what ACE-Step follows: the song, with a female lead moved down an octave (same key)
    ace_source = src["audio_path"]
    lead_hz = _median_pitch(sep["lead_dry_path"])
    analysis["source_lead_hz"] = round(lead_hz) if lead_hz else None
    if lead_hz and lead_hz > FEMALE_LEAD_HZ:
        progress(30, "Female voice in your song: moving the melody down an octave for a male voice...")
        ace_source = _male_guide(sep["lead_dry_path"], original_music, job_dir)

    # 3. ACE-Step sings it in the trained voice
    last = {"pct": 32}
    report = progress

    def set_status(**kw):  # ACE-Step progress -> this job's progress bar
        if kw.get("progress") is not None:
            last["pct"] = int(kw["progress"])
        if kw.get("message"):
            report(last["pct"], kw["message"])
    extra = ", ".join(x for x in ("solo male singer, male vocals only, no female vocals",
                                  "clear lead vocal, crisp diction, every word clearly sung",
                                  f"{round(float(analysis['bpm']))} BPM" if analysis.get("bpm") else "",
                                  analysis.get("key") or analysis.get("detected_key") or "") if x)
    if ai_voice:
        caption = ", ".join(x for x in ("warm emotional male vocals, romantic Bollywood Hindi song", extra) if x)[:512]
    else:
        caption = ace_voice.caption_for(voice, ", ".join(x for x in (ace_voice.VOICES[voice]["caption"], extra) if x))
    res = full_song.generate_with_ace(ace_source, None, lyrics, caption, max(0.1, min(1.0, float(p.ace_strength))),
                                      os.path.join(job_dir, "ace"), set_status, 32, 76, lora=lora)
    analysis.update(engine=f"ACE-Step · {target_name} voice", engine_reason=("ACE-Step's own voice" if ai_voice else "trained ACE voice") + " on the original music",
                    ace_strength=p.ace_strength, lyrics=lyrics, autotune=False, pitch_mode="off")

    # 4. keep only ACE-Step's vocal
    progress(78, "Taking the new vocal out of the ACE song...")
    lead_out = os.path.join(job_dir, "converted_vocals.wav")
    ace_sep = separation.separate_pro(res["path"], os.path.join(job_dir, "ace_stems"), has_music=True,
                                      split_backing=False, dereverb=False)
    _fit_length(ace_sep["vocals_path"], src["audio_path"], lead_out)
    audio_processor.clear_memory()

    # 5. new vocal on the original music
    progress(86, "Putting the new vocal on your song's original music...")
    accompaniment = original_music
    if accompaniment:
        shutil.copyfile(accompaniment, os.path.join(job_dir, "accompaniment.wav"))
        master = audio_processor.master_and_remaster_track(
            vocal_wav=lead_out, inst_wav=accompaniment, output_dir=job_dir, raw_vocal_wav=sep["lead_dry_path"],
            vocal_gain_db=p.vocal_gain_db, inst_gain_db=p.inst_gain_db, reverb_amount=p.reverb_amount,
            echo_amount=p.echo_amount, warmth=p.warmth, clarity=p.clarity, apply_autotune=False,
            progress_cb=progress)
    else:  # the upload had no music: the vocal alone
        master = full_song.master_direct(lead_out, job_dir)
    master.update(vocal_wav=lead_out, raw_vocal_wav=sep["lead_dry_path"], inst_wav=accompaniment or "")

    stems = export_stems(job_dir, {
        "full_song": master["master_wav"],
        "lead_vocal_converted": lead_out,
        "lead_vocal_original_dry": sep["lead_dry_path"],
        "instrumental": accompaniment,
    })
    state = {"params": p.to_dict(), "converter_input": sep["lead_dry_path"], "accompaniment": accompaniment,
             "guide_lead": None, "key": list(key) if key else None, "pitch_options": None, "engine": "ace",
             "engine_reason": analysis["engine_reason"], "strength": 0.0, "separation_engine": sep["engine"],
             "autotune": False}
    with open(os.path.join(job_dir, "pipeline_state.json"), "w") as f:
        json.dump(state, f, indent=2)
    with open(os.path.join(job_dir, "analysis.json"), "w") as f:
        json.dump(analysis, f, indent=2)
    progress(99, "Done")
    return {"meta": meta, "target_name": target_name, "analysis": analysis, "stems": stems, "midi": False,
            "engine": "ace", "engine_label": analysis["engine"], "engine_reason": analysis["engine_reason"],
            "separation_engine": sep["engine"], "autotune": False, "master": master}


def rerender_section(job_dir: str, start: float, end: float, overrides: dict,
                     progress: Callable[[int, str], None]) -> dict:
    """Re-render only [start, end] seconds of the lead with new settings and splice it in."""
    with open(os.path.join(job_dir, "pipeline_state.json")) as f:
        state = json.load(f)
    known = set(JobParams.__dataclass_fields__)
    p = JobParams(**{k: v for k, v in {**state["params"], **{k: v for k, v in overrides.items() if v is not None}}.items()
                     if k in known})
    if p.model_name == "raw":
        raise ValueError("Section re-render needs a neural voice target (not 'raw').")
    if end <= start:
        raise ValueError("end must be after start")

    pad = 0.5  # render with context so the model's edges are clean
    src, sr = sf.read(state["converter_input"], always_2d=True)
    s0 = max(0, int((start - pad) * sr))
    e0 = min(len(src), int((end + pad) * sr))
    seg_path = os.path.join(job_dir, "_section_in.wav")
    sf.write(seg_path, src[s0:e0], sr, subtype="PCM_24")

    pitch_options = state.get("pitch_options")
    if pitch_options is not None:
        pitch_options = dict(pitch_options)
        pitch_options["key"] = tuple(state["key"]) if state.get("key") else None
        if overrides.get("correction_strength") is not None:
            pitch_options["strength"] = float(overrides["correction_strength"])
        if pitch_options.get("mode") == "guide" and state.get("guide_lead"):
            g, gsr = sf.read(state["guide_lead"], always_2d=True)
            gseg = os.path.join(job_dir, "_section_guide.wav")
            sf.write(gseg, g[int(s0 * gsr / sr): int(e0 * gsr / sr)], gsr, subtype="PCM_24")
            pitch_options["guide_audio_path"] = gseg

    progress(30, f"Re-rendering {start:.1f}s - {end:.1f}s...")
    model_info = audio_processor.resolve_model_info(p.model_name)
    engine = state.get("engine", "rvc")
    r = _render(seg_path, "_section_out.wav", job_dir, p, model_info, "seedvc" if engine == "seedvc" else "rvc",
                pitch_options, pitch_options.get("key") if pitch_options else None,
                float(pitch_options.get("strength", 0.0)) if pitch_options else 0.0,
                pitch_options.get("guide_audio_path") if pitch_options else None)
    # Trim the context padding off the rendered section
    out, osr = sf.read(r["path"], always_2d=True)
    lead_pad = (start - s0 / sr)
    trimmed = out[int(lead_pad * osr): int((lead_pad + (end - start)) * osr)]
    trimmed_path = os.path.join(job_dir, "_section_trimmed.wav")
    sf.write(trimmed_path, trimmed, osr, subtype="PCM_24")
    lead = os.path.join(job_dir, "converted_vocals.wav")
    untuned = os.path.join(job_dir, UNTUNED_LEAD)
    if os.path.exists(untuned):
        _splice(untuned, trimmed_path, start, end, untuned)
    cache = os.path.join(job_dir, TUNED_LEAD_CACHE)
    if os.path.exists(cache):
        os.remove(cache)  # stale after the splice; rebuilt next time autotune is switched on
    if state.get("autotune"):
        _final_tune(trimmed_path, tuple(state["key"]) if state.get("key") else None)
    _splice(lead, trimmed_path, start, end, lead)
    vocal_for_mix = lead
    harmony = os.path.join(job_dir, "harmony_vocals.wav")
    if os.path.exists(harmony):
        vocal_for_mix = _mix_harmony(lead, harmony, os.path.join(job_dir, "vocals_with_harmony.wav"))
    progress(70, "Re-mixing...")
    master = audio_processor.master_and_remaster_track(
        vocal_wav=vocal_for_mix, inst_wav=state.get("accompaniment"), output_dir=job_dir,
        raw_vocal_wav=state["converter_input"], vocal_gain_db=p.vocal_gain_db, inst_gain_db=p.inst_gain_db,
        reverb_amount=p.reverb_amount, echo_amount=p.echo_amount, warmth=p.warmth, clarity=p.clarity,
        apply_autotune=False,
    )
    export_stems(job_dir, {"lead_vocal_converted": lead})
    for tmp in ("_section_in.wav", "_section_out.wav", "_section_trimmed.wav", "_section_guide.wav",
                "_section_out_tuned_source.wav"):
        try:
            os.remove(os.path.join(job_dir, tmp))
        except Exception:
            pass
    return master
