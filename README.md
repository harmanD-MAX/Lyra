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

## Features

- **Voice Transformation**: Sing or upload audio and hear it transformed with neural voice models.
- **Pitch Correction**: Natural autotune and timing correction.
- **Stem Separation**: Automatically split vocals, instrumental, and backing tracks.
- **Cloud & Local Storage**: Save songs locally, to Google Drive, or sync with Cloudflare R2.
- **Reel Studio**: Put a converted song on an Instagram reel / post (or any uploaded video), then trim, split and move video and song pieces, mute the original sound, frame for 9:16 / 4:5 / 1:1, colour, add text, and export an MP4 ready to post.

### Instagram links

Public posts and reels import directly. Instagram sometimes asks for a login, especially from cloud servers. Then either upload the video file instead, or export your Instagram cookies to a `cookies.txt` file (with a browser extension like "Get cookies.txt") and set `INSTAGRAM_COOKIES_PATH=/path/to/cookies.txt` in `backend/.env`.

### Download helper (YouTube / Spotify / Instagram links on Colab)

YouTube and Instagram block downloads from cloud servers like Colab, but not from home internet. In Lyra, click **"Download through your computer"** (under the link box), download the helper, unzip it and start `start-helper.bat` (Windows), or on a Mac run `bash start-helper.command` in Terminal (macOS blocks double-clicking downloaded scripts; System Settings → Privacy & Security → Open Anyway also works). While its window is open, links you paste into Lyra download on your computer and are sent to your Lyra for conversion. Needs Python 3, and [Deno](https://deno.com) for YouTube.

### Make full song

After a conversion, **Make full song** makes a new full song from it: same lyrics, melody and music style with a fresh arrangement, always sung by Arijit Singh. [ACE-Step 1.5](https://github.com/ACE-Music/ACE-Step-1.5) (cover mode) writes the song, then Lyra separates its vocal, re-sings it as Arijit Singh and masters the mix. The first time, Lyra installs ACE-Step automatically (`backend/tools/setup_acestep.sh`, about 5-10 minutes and several GB). Needs a GPU (Colab T4 is enough).

### ACE · Arijit (trained voice, no conversion)

Train ACE-Step 1.5 to sing in Arijit Singh's voice once (**Engine → ACE · Arijit → Train his voice**): add 15-30 clean studio songs, and Lyra reads their lyrics, cuts them into 30-60 s pieces and trains a LoRA (a few hours on a Colab T4; Kaggle is safer for long runs). Songs, checkpoints and the finished voice are kept on Google Drive (`MyDrive/lyra-voices/ace/arijit`), and training continues from the last checkpoint after a disconnect. Then pick the **ACE · Arijit** engine: your uploaded song goes straight to ACE-Step, which sings a new version in his voice with only a light master, so nothing is lost to conversion. Make full song uses the trained voice too. Personal use only.

## Architecture

![System overview](docs/architecture/system-overview.png)

![Backend modules](docs/architecture/backend-modules.png)

![Render pipeline](docs/architecture/render-pipeline.png)

![Frontend](docs/architecture/frontend.png)
