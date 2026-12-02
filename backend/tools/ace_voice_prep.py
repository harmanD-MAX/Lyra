"""
Prepare songs for training an ACE-Step voice LoRA (runs inside ACE-Step's environment,
started by backend/ace_voice.py).

    python ace_voice_prep.py request.json

request.json:
    songs        [{"path", "name", "bpm", "key"}]
    out_dir      dataset folder to write (pieces + dataset.json)
    tag          trigger word, e.g. "arijit voice" (prepended to every caption)
    caption      base description of the voice / style
    language     lyrics language for Whisper ("hi")

For every song: Whisper reads the lyrics with timestamps, the song is cut into
30-60 s pieces at pauses between sung lines, and each piece gets its lyrics and a
caption. Pieces with almost no singing are left out (this trains a voice).
Writes dataset.json in ACE-Step's format ({"metadata": {...}, "samples": [...]}).
Progress lines: "LYRA_PROGRESS <percent> <message>".
"""

import json
import os
import subprocess
import sys

MIN_PIECE, TARGET_PIECE, MAX_PIECE = 30.0, 45.0, 60.0


def progress(pct, msg):
    print(f"LYRA_PROGRESS {int(pct)} {msg}", flush=True)


def duration_of(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def cut_points(segments, total):
    """Piece boundaries (seconds) at gaps between sung lines, each piece about 30-60 s."""
    cuts, start = [0.0], 0.0
    for prev, nxt in zip(segments, segments[1:]):
        gap_mid = (prev["end"] + nxt["start"]) / 2.0
        length = gap_mid - start
        if length >= TARGET_PIECE or (length >= MIN_PIECE and nxt["start"] - prev["end"] > 1.5):
            if length <= MAX_PIECE + 15:
                cuts.append(gap_mid)
                start = gap_mid
    if total - start < MIN_PIECE / 2 and len(cuts) > 1:
        cuts.pop()  # a short tail joins the last piece
    cuts.append(total)
    return cuts


def main():
    with open(sys.argv[1]) as f:
        req = json.load(f)
    out_dir = req["out_dir"]
    os.makedirs(out_dir, exist_ok=True)
    import torch

    # Lyrics already read are kept per song (outside the dataset folder), so a stop or a
    # crash only loses the song being read, not the whole step.
    cache_dir = req.get("cache_dir") or os.path.join(out_dir, "_lyrics")
    os.makedirs(cache_dir, exist_ok=True)
    model = {"m": None}

    def read(path):
        st = os.stat(path)
        key = os.path.join(cache_dir, f"{os.path.basename(path)}.{st.st_size}.json")
        if os.path.exists(key):
            with open(key, encoding="utf-8") as f:
                return json.load(f), True
        if model["m"] is None:
            import whisper
            progress(3, "Loading Whisper to read the lyrics...")
            model["m"] = whisper.load_model("large-v3")
        res = model["m"].transcribe(path, language=req.get("language") or None, task="transcribe",
                                    condition_on_previous_text=False)
        segs = [{"start": s["start"], "end": s["end"], "text": s.get("text", ""),
                 "no_speech_prob": s.get("no_speech_prob", 0)} for s in res.get("segments", [])]
        with open(key + ".tmp", "w", encoding="utf-8") as f:
            json.dump(segs, f, ensure_ascii=False)
        os.replace(key + ".tmp", key)
        return segs, False

    songs = req["songs"]
    if req.get("transcribe_only"):
        # one GPU's share of the songs: only read their lyrics into the cache
        for i, song in enumerate(songs):
            name = song.get("name") or os.path.basename(song["path"])
            try:
                read(song["path"])
            except Exception as e:
                print(f"could not read {name}: {e}", flush=True)
            progress(100 * (i + 1) / max(1, len(songs)), f"read {i + 1}/{len(songs)}")
        return

    samples, skipped = [], []
    for i, song in enumerate(songs):
        name = song.get("name") or os.path.basename(song["path"])
        progress(5 + 90 * i / max(1, len(songs)), f"Reading lyrics {i + 1}/{len(songs)}: {name[:40]}")

        total = duration_of(song["path"])
        if total < 40:
            skipped.append({"song": name, "why": "shorter than 40 seconds"})
            continue
        try:
            raw, cached = read(song["path"])
        except Exception as e:
            skipped.append({"song": name, "why": f"could not read it ({e})"})
            continue
        if cached:
            progress(5 + 90 * i / max(1, len(songs)), f"Lyrics {i + 1}/{len(songs)} already read: {name[:40]}")
        # Whisper often rates sung (a cappella) lines as "probably not speech"; keep any line
        # with real text unless Whisper is nearly sure it is silence
        segs = [s for s in raw if len(s.get("text", "").strip()) > 2 and s.get("no_speech_prob", 0) < 0.95]
        if len(segs) < 3:
            skipped.append({"song": name, "why": "almost no singing found"})
            continue
        cuts = cut_points(segs, total)
        stem = f"s{i:03d}"
        for k, (a, b) in enumerate(zip(cuts, cuts[1:])):
            lines = [s["text"].strip() for s in segs if s["start"] >= a - 0.2 and s["end"] <= b + 0.2]
            dedup = []
            for ln in lines:
                if not (len(dedup) >= 2 and dedup[-1] == ln and dedup[-2] == ln):
                    dedup.append(ln)
            if len(dedup) < 2 or b - a < 15:
                continue  # mostly instrumental piece
            piece = os.path.join(out_dir, f"{stem}_{k:02d}.wav")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.2f}", "-to", f"{b:.2f}", "-i", song["path"],
                            "-ac", "2", "-ar", "48000", piece], capture_output=True, check=True)
            bits = [req.get("caption") or ""]
            low = name.lower()
            if any(w in low for w in ("vocals only", "vocal only", "without music", "acapella", "a cappella",
                                      "a capella", "acappella")):
                # so "no instruments" is learned from these words, not from the voice's trigger word
                bits.append("a cappella, vocals only, no instruments")
            if song.get("bpm"):
                bits.append(f"{round(float(song['bpm']))} BPM")
            if song.get("key"):
                bits.append(str(song["key"]))
            samples.append({
                "audio_path": os.path.basename(piece),
                "caption": ", ".join(b for b in bits if b),
                "lyrics": "[Verse]\n" + "\n".join(dedup),
                "bpm": round(float(song["bpm"])) if song.get("bpm") else None,
                "keyscale": song.get("key") or "",
                "duration": round(b - a, 2),
                "is_instrumental": False,
                "genre": "bollywood",
                "language": req.get("language") or "",
            })
    model["m"] = None
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    dataset = {"metadata": {"name": req.get("tag", "voice"), "custom_tag": req.get("tag", ""),
                            "tag_position": "prepend", "genre_ratio": 0, "num_samples": len(samples)},
               "samples": samples}
    with open(os.path.join(out_dir, "dataset.json"), "w", encoding="utf-8") as f:
        json.dump(dataset, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "prep_report.json"), "w") as f:
        json.dump({"pieces": len(samples), "songs": len(songs), "skipped": skipped}, f, indent=2)
    progress(100, f"Prepared {len(samples)} pieces from {len(songs) - len(skipped)} songs")
    print("LYRA_RESULT " + json.dumps({"ok": len(samples) > 0, "pieces": len(samples), "skipped": skipped}), flush=True)


if __name__ == "__main__":
    main()
