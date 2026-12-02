#!/usr/bin/env bash
# Install the ACE-Step 1.5 song engine next to Lyra (used by "Make full song").
#
#   bash backend/tools/setup_acestep.sh
#
# ACE-Step 1.5 (https://github.com/ACE-Music/ACE-Step-1.5, MIT) is cloned into
# backend/third_party/ACE-Step-1.5 (or LYRA_ACESTEP_DIR) and runs in its own uv
# environment as a separate process, so its packages never clash with Lyra's.
# Whisper is added to that environment to read a song's lyrics. Models download
# on first use (several GB). Lyra runs this automatically the first time you
# make a full song.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${LYRA_ACESTEP_DIR:-$HERE/third_party/ACE-Step-1.5}"

if ! command -v uv >/dev/null 2>&1; then
  echo "LYRA_PROGRESS 2 Installing the uv package manager..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

if [ ! -d "$DEST/.git" ]; then
  echo "LYRA_PROGRESS 4 Getting ACE-Step 1.5..."
  mkdir -p "$(dirname "$DEST")"
  git clone --depth 1 https://github.com/ACE-Music/ACE-Step-1.5.git "$DEST"
fi

cd "$DEST"
echo "LYRA_PROGRESS 8 Installing ACE-Step (first time takes a few minutes)..."
uv sync
echo "LYRA_PROGRESS 14 Downloading ACE-Step models (first time only)..."
uv run acestep-download || echo "Model download reported a problem; models will download on first use."
# Whisper reads lyrics. Installed last and straight into ACE-Step's Python, because
# "uv run" / "uv sync" can remove packages that are not in ACE-Step's own lock file.
echo "LYRA_PROGRESS 15 Adding the lyrics reader (Whisper)..."
uv pip install --python "$DEST/.venv/bin/python" openai-whisper soundfile
"$DEST/.venv/bin/python" -c "import whisper, soundfile" || { echo "Whisper could not be installed"; exit 1; }
touch "$DEST/.lyra_ready"
echo "LYRA_PROGRESS 16 ACE-Step is installed."
