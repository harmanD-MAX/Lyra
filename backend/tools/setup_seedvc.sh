#!/usr/bin/env bash
# Install the Seed-VC singing engine next to Lyra, in its own Python environment.
#
#   bash backend/tools/setup_seedvc.sh
#
# Seed-VC (https://github.com/Plachtaa/seed-vc, GPL-3.0) is cloned into LYRA_SEEDVC_DIR
# (default backend/third_party/seed-vc) and run by Lyra as a separate process. Its packages
# pin old versions (torch 2.4, numpy 1.26, transformers 4.46), so they go into a private
# virtual environment (<seed-vc>/.venv) and never touch Lyra's own packages. Its models
# (DiT singing 44k, Whisper-small, BigVGAN, CAMPPlus, RMVPE) download on first use.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="${LYRA_SEEDVC_DIR:-$HERE/third_party/seed-vc}"
VENV="$DEST/.venv"
PYTHON="${PYTHON:-python3}"

if [ -f "$DEST/.lyra_ready" ] && [ -x "$VENV/bin/python" ]; then
  echo "Seed-VC is already installed at $DEST"
  exit 0
fi

if [ ! -d "$DEST/.git" ]; then
  mkdir -p "$(dirname "$DEST")"
  git clone --depth 1 https://github.com/Plachtaa/seed-vc.git "$DEST"
fi

# Its own environment on Python 3.11: Seed-VC pins torch 2.4.0, which has no builds for
# Python 3.13 (Kaggle's current Python). uv downloads a Python 3.11 just for this environment.
SEEDVC_PY="${LYRA_SEEDVC_PY_VERSION:-3.11}"
rm -rf "$VENV"                       # a half-finished earlier attempt
"$PYTHON" -m pip install -q uv 2>/dev/null || pip install -q uv
"$PYTHON" -m uv venv -q --python "$SEEDVC_PY" "$VENV"
PIP=("$PYTHON" -m uv pip install -q --python "$VENV/bin/python")
"$VENV/bin/python" -c "import sys; print('Seed-VC Python', sys.version.split()[0])"

REQ="$DEST/requirements.txt"
if [ "$(uname)" = "Darwin" ] && [ -f "$DEST/requirements-mac.txt" ]; then
  REQ="$DEST/requirements-mac.txt"
fi
# leave out the nightly-torch lines and the desktop/web-UI packages Lyra never uses
FILTERED="$(mktemp)"
grep -v -E -- '--pre|--index-url|^gradio|^FreeSimpleGUI|^sounddevice' "$REQ" > "$FILTERED"
echo "Installing Seed-VC packages into $VENV (a few minutes)..."
"${PIP[@]}" -r "$FILTERED"
rm -f "$FILTERED"

# quick check that the important parts import
"$VENV/bin/python" -c "import torch, librosa, transformers, munch, einops, hydra; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())"

touch "$DEST/.lyra_ready"
echo
echo "Seed-VC installed at $DEST (Python: $VENV/bin/python)"
echo "Restart the Lyra backend; /api/info will report seedvc_available: true."
