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
import shutil
import subprocess
from dataclasses import dataclass, field, asdict
from typing import Callable, Optional

import numpy as np
import soundfile as sf

import audio_processor
import engines
import melody
import expression
import resources
import restore
import separation
import wordcheck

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
    # quality
    vintage: str = "auto"                  # old-song restore: auto (detect) | on | off
    word_check: str = "auto"               # Whisper word check + re-sing unclear lines: auto (GPU only) | on | off
    both_engines: str = "auto"             # sing with RVC and Seed-VC, keep the better one per line: auto (GPU) | on | off
    expression: bool = True                # copy loud/soft shape, breaths and consonants from the original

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
    sung = np.asarray(f0, dtype=np.float64).copy()
    f0 = melody.clean_f0(f0, fps)
    clean = np.asarray(f0, dtype=np.float64).copy()
    guide_f0 = None
    if pitch_options and pitch_options.get("mode") == "guide" and guide_lead:
        gy, gsr = _mono(guide_lead)
        g, gfps = voice_enhance.analyse_f0_rmvpe(gy, gsr)
        guide_f0 = melody.clean_f0(g, gfps)
        if gfps != fps:
            t = np.arange(len(f0)) / fps
            guide_f0 = np.interp(t, np.arange(len(guide_f0)) / gfps, guide_f0)
    if pitch_options:
        f0 = _correct_curve(f0, fps, pitch_options, key, strength, guide_f0, 0, 0, p.retune_ms, p.vibrato)
    try:  # held notes keep the original singer's vibrato
        f0 = melody.restore_vibrato(f0, sung, fps, clean_f0_ref=clean)
    except Exception as e_vib:
        logger.warning(f"Vibrato restore skipped: {e_vib}")
    if harmony_degrees:
        f0 = melody.harmony_f0(np.asarray(f0, dtype=np.float64), fps=fps, key=key, degrees=harmony_degrees)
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

def _note_name(midi: float) -> str:
    m = int(round(midi))
    return f"{melody.NOTE_NAMES[m % 12]}{m // 12 - 1}"


def _range_check(song_f0: Optional[np.ndarray], model_info: dict) -> Optional[dict]:
    """
    Compare the song's sung range with the range of the singer's voice sample. Notes far outside
    what the model has heard are where voices crack or thin out, so they are reported.
    """
    if song_f0 is None or not engines.has_reference(model_info):
        return None
    cache = os.path.join(model_info["dir"], "voice_range.json")
    ref = None
    if os.path.exists(cache):
        with open(cache) as f:
            ref = json.load(f)
    if not ref:
        import voice_enhance
        y, sr = _mono(engines.reference_path(model_info))
        rm = melody.hz_to_midi(voice_enhance.analyse_f0(y, sr))
        rm = rm[rm > 0]
        if len(rm) < 50:
            return None
        ref = {"low": float(np.percentile(rm, 3)), "high": float(np.percentile(rm, 97))}
        try:
            with open(cache, "w") as f:
                json.dump(ref, f)
        except Exception:
            pass
    sm = melody.hz_to_midi(np.asarray(song_f0))
    sm = sm[sm > 0]
    if len(sm) < 50:
        return None
    low, high = float(np.percentile(sm, 2)), float(np.percentile(sm, 98))
    over = max(0.0, high - ref["high"] - 2)
    under = max(0.0, ref["low"] - low - 2)
    return {
        "song": f"{_note_name(low)}-{_note_name(high)}", "voice": f"{_note_name(ref['low'])}-{_note_name(ref['high'])}",
        "too_high": round(over, 1), "too_low": round(under, 1),
        "warning": (f"The song goes about {round(over)} semitones above the highest notes in this voice's sample; "
                    "the top notes may crack or thin out. Try Seed-VC, or the Pitch shift setting."
                    if over >= 1 else
                    f"The song goes about {round(under)} semitones below this voice's sample; low notes may sound weak."
                    if under >= 1 else ""),
    }


LONG_NOTE_S = 1.0          # held notes longer than this get the long-note pass
LONG_NOTE_STEPS = 80       # Seed-VC quality steps for them (the whole song uses 40)
LONG_NOTE_MAX_S = 90.0     # at most this much audio in the extra pass


def _match_level(patch: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Scale `patch` to the loudness of `ref` (both arrays of the same span)."""
    rp = float(np.sqrt(np.mean(patch ** 2)) + 1e-9)
    rr = float(np.sqrt(np.mean(ref ** 2)) + 1e-9)
    return patch * float(np.clip(rr / rp, 0.25, 4.0))


def _seedvc_long_notes(job_dir: str, source: str, lead_out: str, curve: Optional[np.ndarray], fps: float,
                       model_info: dict, p: "JobParams", progress: Callable) -> Optional[dict]:
    """
    Long-note mode for Seed-VC: long held vowels ("hoooo", "aaaa") drift and turn metallic at the
    normal number of quality steps. All of them are collected into one short clip, sung again with
    twice the steps in a single extra Seed-VC pass, and spliced back with soft crossfades.
    """
    if curve is None:
        return None
    notes = [(s / fps, e / fps) for s, e, _ in melody.segment_notes(curve, fps=fps) if (e - s) / fps >= LONG_NOTE_S]
    if not notes:
        return {"notes": 0}
    src, sr = sf.read(source, always_2d=True)
    pad, gap = 0.25, int(0.5 * sr)
    pieces, curves, spans, total = [], [], [], 0.0
    for a, b in notes:
        if total + (b - a) > LONG_NOTE_MAX_S:
            break
        s0, e0 = max(0, int((a - pad) * sr)), min(len(src), int((b + pad) * sr))
        pieces += [src[s0:e0], np.zeros((gap, src.shape[1]))]
        f_s0, f_e0 = int(s0 / sr * fps), int(e0 / sr * fps)
        seg_curve = curve[f_s0:f_e0]
        seg_curve = np.pad(seg_curve, (0, max(0, int(round((e0 - s0) / sr * fps)) - len(seg_curve))))
        curves += [seg_curve, np.zeros(int(round(gap / sr * fps)))]
        spans.append((a, b, s0, e0))
        total += b - a
    progress(83, f"Long-note mode: singing {len(spans)} held notes again with more care...")
    clip = os.path.join(job_dir, "_long_in.wav")
    sf.write(clip, np.concatenate(pieces), sr, subtype="PCM_24")
    out = os.path.join(job_dir, "_long_out.wav")
    engines.convert_seedvc(clip, model_info, out, semitones=p.pitch_shift, diffusion_steps=LONG_NOTE_STEPS,
                           f0_curve=np.concatenate(curves), f0_fps=fps)
    y, osr = sf.read(out, always_2d=True)
    lead, lsr = sf.read(lead_out, always_2d=True)
    pos = 0
    patch_path = os.path.join(job_dir, "_long_patch.wav")
    for a, b, s0, e0 in spans:
        start = pos + int(round((a - s0 / sr) * osr))
        patch = y[start: start + int(round((b - a) * osr))]
        pos += int(round((e0 - s0 + gap) / sr * osr))
        if len(patch) < int(0.2 * osr):
            continue
        ref = lead[int(a * lsr): int(b * lsr)]
        if len(ref):
            patch = _match_level(patch, ref.mean(axis=1, keepdims=True) if ref.shape[1] != patch.shape[1] else ref)
        sf.write(patch_path, patch, osr, subtype="PCM_24")
        _splice(lead_out, patch_path, a, b, lead_out, fade=0.06)
    for tmp in ("_long_in.wav", "_long_out.wav", "_long_patch.wav"):
        try:
            os.remove(os.path.join(job_dir, tmp))
        except Exception:
            pass
    return {"notes": len(spans), "steps": LONG_NOTE_STEPS}


SWITCH_MARGIN = 0.06       # the other engine's line must score this much higher to be used


def _pitch_track(path: str) -> tuple:
    import voice_enhance
    y, sr = _mono(path)
    f0, fps = voice_enhance.analyse_f0_rmvpe(y, sr)
    return np.asarray(f0, dtype=np.float64), float(fps)


def _line_pitch(target: Optional[np.ndarray], tfps: float, sung: np.ndarray, sfps: float, a: float, b: float) -> tuple:
    """(pitch score 0..1, voicing 0..1) of one line: how close the sung pitch is to the intended melody."""
    if target is None:
        return 0.5, 0.5
    ta, tb = int(a * tfps), int(b * tfps)
    tgt = melody.hz_to_midi(np.asarray(target[ta:tb], dtype=np.float64))
    t = (np.arange(ta, ta + len(tgt))) / tfps
    got = melody.hz_to_midi(np.interp(t, np.arange(len(sung)) / sfps, sung))
    want = tgt > 0
    if want.sum() < 5:
        return 1.0, 1.0
    both = want & (got > 0)
    voicing = float(both.sum() / want.sum())
    if both.sum() < 5:
        return 0.0, voicing
    err = 100 * np.abs(got[both] - tgt[both])
    err = np.minimum(err, np.abs(err - 1200))         # an octave slip counts once, not as 1200 cents
    return float(np.clip(1 - np.median(err) / 60.0, 0, 1)), voicing


def _best_engine_per_line(job_dir: str, p: "JobParams", model_info: dict, engine: str, converter_input: str,
                          lead_out: str, main_f0: Optional[np.ndarray], fps: float, pitch_options: Optional[dict],
                          key, strength: float, guide_lead: Optional[str], progress: Callable) -> Optional[dict]:
    """
    Sing the song with the other engine as well and keep, line by line, whichever version
    reads clearer (Whisper), sits closer to the intended melody and has no dropouts or cracks.
    Returns a summary (and per-line word results for the word check), or None when not possible.
    """
    alt = "seedvc" if engine == "rvc" else "rvc"
    if p.both_engines == "off" or not engines.engine_options(model_info).get(alt):
        return None
    if p.both_engines == "auto" and not wordcheck.has_gpu():
        return {"skipped": "no GPU (turn it on to run it on the CPU)"}
    label = engines.ENGINE_LABELS.get(alt, alt)
    progress(79, f"Singing the song with {label} too, to keep the best engine for every line...")
    r_alt = _render(converter_input, "converted_vocals_alt.wav", job_dir, p, model_info, alt,
                    pitch_options, key, strength, guide_lead)
    if r_alt.get("engine") != alt:
        return None
    alt_path = r_alt["path"]
    if alt == "seedvc" and r_alt.get("f0") is not None:
        try:
            _seedvc_long_notes(job_dir, converter_input, alt_path, r_alt["f0"] / (2 ** (p.pitch_shift / 12.0)),
                               r_alt["fps"], model_info, p, progress)
        except Exception as e_ln:
            logger.warning(f"Long-note pass on the second engine skipped: {e_ln}")

    progress(81, "Comparing both engines line by line (words, pitch, cracks)...")
    src16 = wordcheck.load16(converter_input)
    use_words = wordcheck.available() and p.word_check != "off" and (wordcheck.has_gpu() or p.word_check == "on")
    texts, src_texts = None, None
    if use_words:
        # lines and their original words come from Whisper's own timestamps on the original vocal
        found = wordcheck.source_lines(src16, "hi")
        spans = [(l["start"], l["end"]) for l in found]
        if spans:
            # all three read from exactly the same windows, so the texts describe the same moment
            m16, a16 = wordcheck.load16(lead_out), wordcheck.load16(alt_path)
            cut = lambda y, a, b: y[int(a * 16000): int(b * 16000)]
            k = len(spans)
            got = wordcheck.transcribe([cut(src16, a, b) for a, b in spans] + [cut(m16, a, b) for a, b in spans]
                                       + [cut(a16, a, b) for a, b in spans], "hi")
            src_texts, texts = got[:k], got[k:]
    else:
        spans = wordcheck.phrases(src16)
    if not spans:
        return None
    main_p, mfps = _pitch_track(lead_out)
    alt_p, afps = _pitch_track(alt_path)

    n = len(spans)
    lines, switched = [], 0
    alt_audio, asr = sf.read(alt_path, always_2d=True)
    main_audio, msr = sf.read(lead_out, always_2d=True)
    patch_path = os.path.join(job_dir, "_best_patch.wav")
    for i, (a, b) in enumerate(spans):
        pm, vm = _line_pitch(main_f0, fps, main_p, mfps, a, b)
        pa, va = _line_pitch(r_alt.get("f0"), r_alt.get("fps", fps), alt_p, afps, a, b)
        ts = tm = ta = ""
        wm = wa = None
        judged = False
        if texts:
            ts, tm, ta = src_texts[i], texts[i], texts[n + i]
            wm, jm = wordcheck.judge(ts, tm, b - a)
            wa, ja = wordcheck.judge(ts, ta, b - a)
            judged = jm and ja
        if judged:
            sm, sa = 0.5 * wm + 0.3 * pm + 0.2 * vm, 0.5 * wa + 0.3 * pa + 0.2 * va
        else:  # Whisper could not read this line reliably: judge by pitch and cracks only
            sm, sa = 0.6 * pm + 0.4 * vm, 0.6 * pa + 0.4 * va
        use_alt = sa > sm + SWITCH_MARGIN
        if use_alt:
            patch = alt_audio[int(a * asr): int(b * asr)]
            ref = main_audio[int(a * msr): int(b * msr)]
            if len(patch) and len(ref):
                if ref.shape[1] != patch.shape[1]:
                    ref = ref.mean(axis=1, keepdims=True)
                    patch = patch.mean(axis=1, keepdims=True)
                sf.write(patch_path, _match_level(patch, ref), asr, subtype="PCM_24")
                _splice(lead_out, patch_path, a, b, lead_out, fade=0.04)
                switched += 1
            else:
                use_alt = False
        word = wa if use_alt else wm
        lines.append({"start": round(float(a), 2), "end": round(float(b), 2),
                      "engine": alt if use_alt else engine,
                      "score": round(float(word), 2) if word is not None else None,
                      "source_text": ts, "converted_text": ta if use_alt else tm, "judged": judged,
                      "weak": bool(judged and word < wordcheck.WEAK_BELOW),
                      "fixed": bool(use_alt), "fixed_with": alt if use_alt else None})
    for tmp in ("_best_patch.wav", "converted_vocals_alt.wav"):
        try:
            os.remove(os.path.join(job_dir, tmp))
        except Exception:
            pass
    return {"alt_engine": alt, "lines": n, "from_alt": switched, "word_lines": lines if texts else None}


MAX_WORD_FIXES = 10


def _word_check_and_fix(job_dir: str, p: "JobParams", model_info: dict, engine: str, converter_input: str,
                        lead_out: str, pitch_options: Optional[dict], key, strength: float,
                        guide_lead: Optional[str], progress: Callable) -> Optional[dict]:
    """
    Whisper reads every sung line of the original and of the converted lead. Lines whose words
    changed are re-sung with the other engine; the new take is kept only if its words read clearly
    better. Returns {lines, weak, fixed, ...} for analysis.json, or None when the check is off.
    """
    if p.word_check == "off" or not wordcheck.available():
        return None
    if p.word_check == "auto" and not wordcheck.has_gpu():
        return {"skipped": "no GPU (turn the word check on to run it on the CPU)"}
    progress(85, "Checking every line's words against the original (Whisper)...")
    lines = wordcheck.check(converter_input, lead_out, "hi")
    weak = sorted([l for l in lines if l["weak"]], key=lambda l: l["score"])[:MAX_WORD_FIXES]
    alt = "seedvc" if engine == "rvc" else "rvc"
    can_alt = bool(engines.engine_options(model_info).get(alt))
    # without the other engine, RVC re-sings the line with clearer settings instead
    fix_engine = alt if can_alt else engine
    fix_p = p if can_alt else _clarity_params(p, model_info)
    fixed = 0
    if weak and (can_alt or engine == "rvc"):
        src, sr = sf.read(converter_input, always_2d=True)
        how = engines.ENGINE_LABELS.get(alt, alt) if can_alt else "clearer settings"
        for i, line in enumerate(weak):
            progress(86, f"Re-singing unclear line {i + 1}/{len(weak)} with {how}...")
            a, b, pad = line["start"], line["end"], 0.4
            s0, e0 = max(0, int((a - pad) * sr)), min(len(src), int((b + pad) * sr))
            seg = os.path.join(job_dir, "_wfix_in.wav")
            sf.write(seg, src[s0:e0], sr, subtype="PCM_24")
            po = dict(pitch_options) if pitch_options else None
            g_path = None
            if po and po.get("mode") == "guide" and guide_lead:
                g, gsr = sf.read(guide_lead, always_2d=True)
                g_path = os.path.join(job_dir, "_wfix_guide.wav")
                sf.write(g_path, g[int(s0 * gsr / sr): int(e0 * gsr / sr)], gsr, subtype="PCM_24")
                po["guide_audio_path"] = g_path
            try:
                r = _render(seg, "_wfix_out.wav", job_dir, fix_p, model_info, fix_engine, po, key, strength, g_path)
            except Exception as e_r:
                logger.warning(f"Re-singing line {a:.1f}s failed: {e_r}")
                continue
            if r.get("engine") != fix_engine:
                continue  # the other engine fell back; nothing new to compare
            out, osr = sf.read(r["path"], always_2d=True)
            lead_pad = a - s0 / sr
            patch = out[int(lead_pad * osr): int((lead_pad + (b - a)) * osr)]
            patch_path = os.path.join(job_dir, "_wfix_patch.wav")
            sf.write(patch_path, patch, osr, subtype="PCM_24")
            new_score, ok, new_text = wordcheck.score_clip(line["source_text"], wordcheck.load16(patch_path), b - a)
            line["score_alt"] = round(new_score, 2)
            if ok and new_score >= line["score"] + 0.08:
                _splice(lead_out, patch_path, a, b, lead_out)
                line.update(fixed=True, fixed_with=fix_engine if can_alt else "clearer settings",
                            converted_text=new_text, score=round(new_score, 2),
                            weak=new_score < wordcheck.WEAK_BELOW)
                fixed += 1
        for tmp in ("_wfix_in.wav", "_wfix_out.wav", "_wfix_patch.wav", "_wfix_guide.wav"):
            try:
                os.remove(os.path.join(job_dir, tmp))
            except Exception:
                pass
    shown = [l for l in lines if l["weak"] or l.get("fixed")]
    judged = [l["score"] for l in lines if l.get("judged")]
    return {
        "lines": len(lines),
        "judged": len(judged),
        "weak": [{k: l.get(k) for k in ("start", "end", "score", "score_alt", "source_text", "converted_text", "fixed", "fixed_with")}
                 for l in shown],
        "fixed": fixed,
        "other_engine": alt if can_alt else None,
        "clarity": round(float(np.mean(judged)), 2) if judged else None,
    }


def _clarity_params(p: "JobParams", model_info: dict) -> "JobParams":
    """
    RVC settings that favour clear words over likeness: a low protect value keeps more of the
    original consonant features, and a lower index rate leans less on the voice's stored snippets.
    Used to re-sing a line when the other engine is not available.
    """
    from dataclasses import replace
    base = p.index_rate if p.index_rate is not None else model_info.get("default_index_rate", 0.28)
    # protect: LOWER keeps more of the original consonant sound (0.5 would switch it off)
    return replace(p, protect=0.12, index_rate=max(0.05, float(base) * 0.35))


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

    # 0. Old song mode: detect an old recording and put it back at standard tuning
    vintage = None
    if p.mode == "convert" and p.has_music and not is_raw and p.vintage != "off":
        try:
            progress(18, "Checking whether this is an old recording...")
            vintage = restore.detect(src["audio_path"])
            vintage["on"] = p.vintage == "on" or vintage["vintage"]
            if vintage["on"] and abs(vintage["tuning_cents"]) >= 15:
                progress(20, f"Old song: correcting tape speed ({vintage['tuning_cents']:+.0f} cents off standard tuning)...")
                fixed = os.path.join(job_dir, "input_speed_fixed.wav")
                restore.fix_tape_speed(src["audio_path"], fixed, vintage["tuning_cents"])
                src["audio_path"] = fixed
                vintage["speed_fixed"] = True
        except Exception as e_vin:
            logger.warning(f"Old-song check skipped: {e_vin}")
            vintage = None
    old_song = bool(vintage and vintage.get("on"))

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
        split_backing=p.split_backing and p.has_music and (full_clean or old_song or not resources.LITE),
        dereverb=(p.dereverb or old_song) and (full_clean or old_song or not resources.LITE),
        gate_bleed=(full_clean or old_song) and p.has_music,
        progress_cb=progress,
        ensemble=old_song and not resources.LITE,
    )
    converter_input = sep["lead_dry_path"]
    if old_song:
        try:
            progress(57, "Old song: removing tape hiss from the vocal...")
            clean = os.path.join(job_dir, "vocals_lead_dry_restored.wav")
            vintage["denoise"] = restore.denoise(converter_input, clean)
            converter_input = clean
        except Exception as e_dn:
            logger.warning(f"Hiss removal skipped: {e_dn}")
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

        # 6a. Long-note mode for Seed-VC: held vowels sung again with more quality steps
        if engine == "seedvc" and f0 is not None:
            try:
                ln = _seedvc_long_notes(job_dir, converter_input, lead_out, f0 / (2 ** (p.pitch_shift / 12.0)),
                                        fps, model_info, p, progress)
                if ln:
                    analysis["long_notes"] = ln
            except Exception as e_ln:
                logger.warning(f"Long-note pass skipped: {e_ln}")

        # 6b. Best engine per line (both engines), then the word check on the result
        best = None
        try:
            best = _best_engine_per_line(job_dir, p, model_info, engine, converter_input, lead_out, f0, fps,
                                         pitch_options, key, strength, guide_lead, progress)
            if best:
                analysis["best_engine"] = {k: v for k, v in best.items() if k != "word_lines"}
        except Exception as e_be:
            logger.warning(f"Best-engine-per-line skipped: {e_be}")
        try:
            if best and best.get("word_lines"):
                wl = best["word_lines"]
                scored = [l["score"] for l in wl if l["score"] is not None and l.get("judged")]
                analysis["word_check"] = {
                    "lines": len(wl), "fixed": best["from_alt"],
                    "other_engine": best["alt_engine"],
                    "clarity": round(float(np.mean(scored)), 2) if scored else None,
                    "judged": len(scored),
                    "weak": [l for l in wl if l["weak"] or (l["fixed"] and l.get("judged"))],
                }
            else:
                spots = _word_check_and_fix(job_dir, p, model_info, engine, converter_input, lead_out,
                                            pitch_options, key, strength, guide_lead, progress)
                if spots is not None:
                    analysis["word_check"] = spots
        except Exception as e_wc:
            logger.warning(f"Word check skipped: {e_wc}")
        finally:
            wordcheck.unload()

        # 6c. Expression: the original's loud/soft shape, breaths and consonants
        lowpass = None
        if old_song and vintage.get("rolloff_hz") and vintage["rolloff_hz"] < 15000:
            lowpass = float(vintage["rolloff_hz"]) + 1500.0
        if p.expression or lowpass:
            try:
                progress(87, "Bringing back the original's soft parts, breaths and consonants...")
                analysis["expression"] = expression.apply(
                    converter_input, lead_out, lead_out,
                    loudness=0.7 if p.expression else 0.0, consonants=0.6 if p.expression else 0.0,
                    breaths=0.5 if p.expression else 0.0, lowpass_hz=lowpass)
            except Exception as e_ex:
                logger.warning(f"Expression transfer skipped: {e_ex}")
    if vintage:
        analysis["old_song"] = vintage
    if not is_raw:
        try:
            rc = _range_check(f0, model_info)
            if rc:
                analysis["range"] = rc
        except Exception as e_rc:
            logger.warning(f"Range check skipped: {e_rc}")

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
        "lowpass_hz": (float(vintage["rolloff_hz"]) + 1500.0) if old_song and vintage.get("rolloff_hz", 99999) < 15000 else None,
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

def _job_file(job_dir: str, recorded: Optional[str], fallbacks=()) -> Optional[str]:
    """A file a finished job recorded, found again even if the job folder moved or it was cleaned up."""
    cands = []
    if recorded:
        cands += [recorded, os.path.join(job_dir, os.path.basename(recorded))]
    cands += [os.path.join(job_dir, f) for f in fallbacks]
    for c in cands:
        if c and os.path.exists(c) and os.path.getsize(c) > 1000:
            try:
                sf.info(c)          # skip files that exist but cannot be opened (half-copied, broken)
            except Exception:
                continue
            return c
    return None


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
    # the job folder may have moved (My Songs) and older jobs had their clean lead deleted:
    # fall back to the full vocal stem, which every job keeps
    state["converter_input"] = _job_file(job_dir, state.get("converter_input"),
                                         ("vocals_lead_dry_restored.wav", "vocals_lead_dry.wav", "vocals.wav"))
    if not state["converter_input"]:
        raise FileNotFoundError("This song's vocal is no longer on the server, so it can't be re-sung. Convert it again.")
    state["accompaniment"] = _job_file(job_dir, state.get("accompaniment"), ("accompaniment.wav", "instrumental.wav"))
    state["guide_lead"] = _job_file(job_dir, state.get("guide_lead"))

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
    engine = "seedvc" if engine == "seedvc" else "rvc"
    used = engine
    asked = overrides.get("engine")
    if asked in ("rvc", "seedvc") and asked != engine:
        if engines.engine_options(model_info).get(asked):
            engine = used = asked
        elif engine == "rvc":
            # the other engine is not set up: re-sing with RVC settings that favour clear words
            p = _clarity_params(p, model_info)
            used = "clearer settings"
    r = _render(seg_path, "_section_out.wav", job_dir, p, model_info, engine,
                pitch_options, pitch_options.get("key") if pitch_options else None,
                float(pitch_options.get("strength", 0.0)) if pitch_options else 0.0,
                pitch_options.get("guide_audio_path") if pitch_options else None)
    # Trim the context padding off the rendered section
    out, osr = sf.read(r["path"], always_2d=True)
    lead_pad = (start - s0 / sr)
    trimmed = out[int(lead_pad * osr): int((lead_pad + (end - start)) * osr)]
    trimmed_path = os.path.join(job_dir, "_section_trimmed.wav")
    sf.write(trimmed_path, trimmed, osr, subtype="PCM_24")
    if p.expression:
        try:
            src_part = os.path.join(job_dir, "_section_src.wav")
            sf.write(src_part, src[int(start * sr): int(end * sr)], sr, subtype="PCM_24")
            expression.apply(src_part, trimmed_path, trimmed_path, lowpass_hz=state.get("lowpass_hz"))
        except Exception as e_ex:
            logger.warning(f"Expression on the re-rendered part skipped: {e_ex}")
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
    master["resung_with"] = used if r.get("engine") == engine else f"{r.get('engine')} (fallback)"
    for tmp in ("_section_in.wav", "_section_out.wav", "_section_trimmed.wav", "_section_guide.wav", "_section_src.wav",
                "_section_out_tuned_source.wav"):
        try:
            os.remove(os.path.join(job_dir, tmp))
        except Exception:
            pass
    return master
