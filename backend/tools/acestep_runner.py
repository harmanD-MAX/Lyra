"""
Runs inside ACE-Step 1.5's own environment (started by backend/full_song.py).

    python acestep_runner.py request.json

request.json:
    acestep_dir   ACE-Step checkout
    source        the converted song (melody, structure, music style come from it)
    lyrics_from   a vocal to read the lyrics from with Whisper, when "lyrics" is empty
    lyrics        lyrics text (optional)
    language      lyrics language for Whisper / ACE-Step ("hi" by default)
    caption       style description
    strength      audio_cover_strength, how closely the new song follows the source (0..1)
    duration      seconds (<= 0: same as the source)
    model         ACE-Step DiT model, e.g. acestep-v15-turbo
    lora_path     optional trained voice LoRA folder (adapter_config.json + adapter_model.safetensors)
    lora_scale    its strength (default 1.0)
    seed          random seed
    out_dir       where to write song.wav, lyrics.txt and result.json

Progress lines on stdout: "LYRA_PROGRESS <percent> <message>".
"""

import json
import os
import sys
import time
import traceback


def progress(pct, msg):
    print(f"LYRA_PROGRESS {int(pct)} {msg}", flush=True)


def read_lyrics(vocal_path, language):
    """Lyrics from the song's own vocal (Whisper large-v3), split into sections at long pauses."""
    import whisper
    import torch
    progress(22, "Reading the song's lyrics (Whisper)...")
    model = whisper.load_model("large-v3")
    res = model.transcribe(vocal_path, language=language or None, task="transcribe",
                           condition_on_previous_text=False)
    lines, last_end = [], None
    for seg in res.get("segments", []):
        text = seg["text"].strip()
        if not text:
            continue
        if lines and lines[-1] == text and len(lines) > 1 and lines[-2] == text:
            continue  # Whisper sometimes repeats a line over and over in music
        if last_end is not None and seg["start"] - last_end > 2.5:
            lines.append("")
        lines.append(text)
        last_end = seg["end"]
    sections, cur = [], []
    for ln in lines + [""]:
        if ln:
            cur.append(ln)
        elif cur:
            sections.append(cur)
            cur = []
    del model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return "\n\n".join(("[Verse]" if i % 2 == 0 else "[Chorus]") + "\n" + "\n".join(s)
                       for i, s in enumerate(sections))


def main():
    with open(sys.argv[1]) as f:
        req = json.load(f)
    out_dir = req["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    result = {"ok": False}
    try:
        lyrics = (req.get("lyrics") or "").strip()
        if not lyrics and req.get("lyrics_from"):
            lyrics = read_lyrics(req["lyrics_from"], req.get("language") or "hi")
        with open(os.path.join(out_dir, "lyrics.txt"), "w", encoding="utf-8") as f:
            f.write(lyrics)
        result["lyrics"] = lyrics

        progress(32, "Loading the song engine (ACE-Step 1.5)...")
        ace = req["acestep_dir"]
        sys.path.insert(0, ace)
        os.chdir(ace)
        from acestep.handler import AceStepHandler
        from acestep.llm_inference import LLMHandler
        from acestep.inference import GenerationParams, GenerationConfig, generate_music

        model = req.get("model") or "acestep-v15-turbo"
        dit = AceStepHandler()
        dit.initialize_service(project_root=ace, config_path=model, device="cuda")
        llm = LLMHandler()  # cover mode skips the language model; not loading it saves GPU memory
        if req.get("lora_path"):
            progress(36, "Loading the trained voice...")
            msg = dit.add_voice_lora(req["lora_path"], float(req.get("lora_scale", 1.0)))
            if not str(msg).startswith("✅"):
                raise RuntimeError(f"Could not load the trained voice: {msg}")

        duration = float(req.get("duration") or 0)
        if duration <= 0:
            import soundfile as sf
            duration = min(600.0, sf.info(req["source"]).duration)

        last_err = ""
        langs = [req.get("language") or "hi", "unknown"]
        for lang in dict.fromkeys(langs):
            progress(40, "Singing the new song in the trained voice..." if req.get("lora_path")
                     else "Writing the new song (music + natural voice)...")
            t0 = time.time()
            try:  # an unknown language code may be refused here or during generation
                params = GenerationParams(
                    task_type="cover", src_audio=req["source"],
                    caption=(req.get("caption") or "")[:512], lyrics=(lyrics or "[Instrumental]")[:4096],
                    audio_cover_strength=float(req.get("strength", 0.7)), vocal_language=lang,
                    duration=duration, seed=int(req.get("seed", 42)),
                    shift=3.0 if "turbo" in model else 1.0, thinking=False,
                )
                config = GenerationConfig(batch_size=1, use_random_seed=False, seeds=[int(req.get("seed", 42))],
                                          audio_format="wav")
                res = generate_music(dit, llm, params, config, save_dir=out_dir)
            except Exception as e:  # e.g. a language code it does not know
                last_err = str(e)
                continue
            if res.success and res.audios:
                dest = os.path.join(out_dir, "song.wav")
                os.replace(res.audios[0]["path"], dest)
                result.update(ok=True, path=dest, language=lang, seconds=round(time.time() - t0))
                break
            last_err = res.error or "no audio"
        if not result["ok"]:
            result["error"] = f"ACE-Step could not make the song: {last_err}"
    except Exception as e:
        result["error"] = f"{e.__class__.__name__}: {e}"
        traceback.print_exc()
    with open(os.path.join(out_dir, "result.json"), "w") as f:
        json.dump(result, f, indent=2)
    print("LYRA_RESULT " + json.dumps({"ok": result["ok"]}), flush=True)


if __name__ == "__main__":
    main()
