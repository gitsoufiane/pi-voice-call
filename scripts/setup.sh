#!/bin/sh
# Installs the local voice engine: its source, a Python environment, and the models (about 10 GB).
# Safe to run again. Location: $PI_CALL_HOME, default ~/.local/share/pi-voice-call
set -eu

COMMIT=81cb554eac734f47f0b5236f49af46a12a375551
here=$(cd "$(dirname "$0")/.." && pwd)
home=${PI_CALL_HOME:-$HOME/.local/share/pi-voice-call}

fail() { echo "setup: $1" >&2; exit 1; }
[ "$(uname -s)-$(uname -m)" = Darwin-arm64 ] || fail "this needs a Mac with Apple Silicon"
command -v git >/dev/null || fail "git is missing"
command -v uv >/dev/null || fail "uv is missing: https://docs.astral.sh/uv/"

mkdir -p "$home"
[ -d "$home/AmphionLive/.git" ] || git clone --quiet https://github.com/AmphionTeam/AmphionLive "$home/AmphionLive"
git -C "$home/AmphionLive" checkout --quiet "$COMMIT"

[ -x "$home/venv/bin/python" ] || uv venv --quiet --python 3.12 "$home/venv"
# --no-deps: the list is complete. A full resolve adds curated-transformers, which breaks the engine.
VIRTUAL_ENV="$home/venv" uv pip install --quiet --no-deps -r "$here/engine/requirements.txt"

PYTHONPATH="$here/engine" "$home/venv/bin/python" - "$@" <<'PY'
import sys
from huggingface_hub import hf_hub_download, snapshot_download
from turns import TURN_FILE, TURN_MODEL, TURN_REVISION

models = sys.argv[1:] or ["AmphionLive/AmphionLive-1.0-9B-MLX-4bit"]
for model in [*models, "mlx-community/Kokoro-82M-bf16"]:
    print("model:", model, flush=True)
    snapshot_download(model)
print("model:", TURN_MODEL, flush=True)
hf_hub_download(TURN_MODEL, TURN_FILE, revision=TURN_REVISION)
PY
echo "Ready. In Pi, type /call"
