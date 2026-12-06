# Lyra

AI vocal studio to transform singing takes, polish pitch and timing, and export stems.

## Quick Start

```bash
# install dependencies
pip install -r backend/requirements.txt

# start in lite mode (great for macs or lower ram)
./start-lite.sh

# or start for full development
cd backend && python -m uvicorn app:app --port 8000
cd frontend && npm run dev
```

Open `http://localhost:8000` (or `http://localhost:3000` in dev mode) in your browser.

## Cloud Setup

### Google Colab
Run in a GPU notebook:
```python
!git clone https://github.com/harmanD-MAX/Lyra.git
%cd Lyra
!bash start-colab.sh
```

### Kaggle
In a notebook with GPU T4 enabled:
```python
!git clone https://github.com/harmanD-MAX/Lyra.git /kaggle/working/Lyra
!bash /kaggle/working/Lyra/start-kaggle.sh
```

**Train Seed-VC on a singer:** on the song page click **Seed-VC → Train**, paste a YouTube playlist of the singer's songs (a cappella "vocals only" playlists are best) and pick how many songs (25 recommended) and the quality (Best: 5,000 steps, about 2 hours on a T4). Lyra downloads the songs, cleans the vocals, cuts clips and fine-tunes Seed-VC on the second GPU, saving progress every 500 steps to `/kaggle/working` so it continues after a restart. When it finishes, the Seed-VC engine sings with the trained voice.

**Your own voice:** on the song page click **+ Your voice**, name it, then upload 15-30 minutes of your singing (or a YouTube playlist of it) and train. Lyra cleans the recordings, trains Seed-VC on them, and after that you can convert any song into your voice.

**Seed-VC on Kaggle (optional second engine):** run `!touch /kaggle/working/.lyra_use_seedvc` once, then start Lyra as usual. Seed-VC installs itself in the background into `/tmp` in its own Python environment (5-8 minutes each session; progress in `/tmp/seedvc_install.log`), so Lyra's own packages are never changed.

## Features

- **Voice Transformation**: Sing or upload audio and hear it transformed with neural voice models.
- **Pitch Correction**: Natural autotune and timing correction.
- **Stem Separation**: Automatically split vocals, instrumental, and backing tracks.
- **Cloud & Local Storage**: Save songs locally, to Google Drive, or sync with Cloudflare R2.
- **Reel Studio**: Put a converted song on an Instagram reel / post (or any uploaded video), then trim, split and move video and song pieces, mute the original sound, frame for 9:16 / 4:5 / 1:1, colour, add text, and export an MP4 ready to post.

### Natural singing and clear words

- **Keep soft parts & breaths** (on by default): after conversion Lyra copies the original's loud/soft shape, breaths and consonant noise onto the new vocal, so gentle lines stay gentle and Hindi aspirated sounds (ठ, थ, ध, भ, ह: "thahra", not "tehra") survive.
- **Fix this part** (when Seed-VC is installed): re-sings 6 seconds at the playhead with the other engine.
- **Old song (80s/90s)**: auto-detected (dull top end or mono). Corrects tape speed to standard tuning, uses a second vocal model for a cleaner vocal, removes tape hiss and echo, and matches the new vocal to the old sound.
- RVC now repairs pitch-tracker octave flips, keeps sudden leaps sharp, and leans less on its index during soft lines and long held notes ("hoooo", "aaaa"), which removes the watery sound there.
- A warning appears when a song goes well above or below the range of the singer's voice sample.
- **Best engine for every line** (on with a GPU, when a singer has both engines): the song is sung with RVC and Seed-VC, and every line keeps the version with truer pitch and no dropouts or cracks.
- **Long notes**: held notes keep the original singer's vibrato (both engines), and with Seed-VC all held notes are sung again in one extra pass with twice the quality steps.

### Instagram links

Public posts and reels import directly. Instagram sometimes asks for a login, especially from cloud servers. Then either upload the video file instead, or export your Instagram cookies to a `cookies.txt` file (with a browser extension like "Get cookies.txt") and set `INSTAGRAM_COOKIES_PATH=/path/to/cookies.txt` in `backend/.env`.

### Download helper (YouTube / Spotify / Instagram links on Colab)

YouTube and Instagram block downloads from cloud servers like Colab, but not from home internet. In Lyra, click **"Download through your computer"** (under the link box), download the helper, unzip it and start `start-helper.bat` (Windows), or on a Mac run `bash start-helper.command` in Terminal (macOS blocks double-clicking downloaded scripts; System Settings → Privacy & Security → Open Anyway also works). While its window is open, links you paste into Lyra download on your computer and are sent to your Lyra for conversion. Needs Python 3, and [Deno](https://deno.com) for YouTube.

## Architecture

![System overview](docs/architecture/system-overview.png)

![Backend modules](docs/architecture/backend-modules.png)

![Render pipeline](docs/architecture/render-pipeline.png)

![Frontend](docs/architecture/frontend.png)
