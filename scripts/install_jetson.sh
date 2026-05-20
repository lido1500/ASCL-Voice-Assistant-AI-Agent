#!/usr/bin/env bash
# ============================================================================
# One-shot Jetson AGX Orin bootstrap for ASCL AI Assistance Tool.
# Assumes: Ubuntu 20.04, JetPack 5.1.2 (L4T 35.3), Python 3.8 present.
#
# Run from the repository root as the user that will own the service.
# ============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="${APP_DIR:-$REPO_ROOT}"
SQLITE_PREFIX="${SQLITE_PREFIX:-/opt/sqlite}"
PIPER_DIR="${PIPER_DIR:-/opt/piper}"
PIPER_VOICES_DIR="${PIPER_VOICES_DIR:-/opt/piper/voices}"

echo "=== [1/10] System dependencies ==="
sudo apt update
sudo apt install -y \
    python3.8 python3.8-venv python3.8-dev python3-pip \
    git wget curl build-essential libssl-dev libffi-dev \
    libsndfile1 portaudio19-dev \
    ffmpeg alsa-utils pulseaudio-utils \
    pkg-config libopenblas-dev

echo "=== [2/10] SQLite >= 3.35 (ChromaDB requirement) ==="
if [ ! -f "$SQLITE_PREFIX/lib/libsqlite3.so" ]; then
    bash "$REPO_ROOT/scripts/compile_sqlite.sh"
else
    echo ">> SQLite already present at $SQLITE_PREFIX"
fi
export LD_LIBRARY_PATH="$SQLITE_PREFIX/lib:${LD_LIBRARY_PATH:-}"

echo "=== [3/10] Ollama ==="
if ! command -v ollama >/dev/null; then
    curl -fsSL https://ollama.com/install.sh | sh
fi
sudo systemctl enable --now ollama
# Wait for it to be responsive before pulling
for i in 1 2 3 4 5 6 7 8 9 10; do
    if curl -sf http://127.0.0.1:11434/api/tags >/dev/null; then
        break
    fi
    echo ">> Waiting for Ollama to come up..."
    sleep 2
done

bash "$REPO_ROOT/scripts/ollama_pull_models.sh"

echo "=== [4/10] Piper binary ==="
if [ ! -x "$PIPER_DIR/piper" ]; then
    sudo mkdir -p "$PIPER_DIR"
    cd /tmp
    wget -O piper.tgz \
      "https://github.com/rhasspy/piper/releases/download/v1.2.0/piper_linux_aarch64.tar.gz"
    sudo tar xzf piper.tgz -C /opt
    sudo chown -R "$USER":"$USER" "$PIPER_DIR"
fi

echo "=== [5/10] Piper voices ==="
mkdir -p "$PIPER_VOICES_DIR"
PIPER_VOICES_DIR="$PIPER_VOICES_DIR" bash "$REPO_ROOT/scripts/download_piper_voices.sh"

echo "=== [6/10] Python virtualenv ==="
cd "$APP_DIR"
python3.8 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --upgrade pip wheel setuptools

echo "=== [7/10] NVIDIA L4T PyTorch 2.0.0 (JetPack 5.1.2) ==="
TORCH_URL="https://developer.download.nvidia.com/compute/redist/jp/v512/pytorch/torch-2.0.0+nv23.05-cp38-cp38-linux_aarch64.whl"
pip install --no-cache-dir "$TORCH_URL"

echo "=== [8/10] Application dependencies ==="
pip install -r "$REPO_ROOT/requirements.txt"

echo "=== [9/10] Environment file + knowledge ingest ==="
if [ ! -f "$APP_DIR/.env" ]; then
    cp "$APP_DIR/.env.example" "$APP_DIR/.env"
    echo ">> Created .env --- edit ASCL_ADMIN_TOKEN before running."
fi

echo ">> Ingesting knowledge base..."
PYTHONPATH="$APP_DIR/src" LD_LIBRARY_PATH="$SQLITE_PREFIX/lib" \
    "$APP_DIR/.venv/bin/python" -m ascl.rag.ingest --clear || true

echo "=== [10/10] systemd service ==="
sudo cp "$REPO_ROOT/systemd/ascl-voice-agent.service" \
        /etc/systemd/system/ascl-voice-agent.service
# Expand {{APP_DIR}} placeholder to actual path
sudo sed -i "s|{{APP_DIR}}|$APP_DIR|g" /etc/systemd/system/ascl-voice-agent.service
sudo sed -i "s|{{SQLITE_PREFIX}}|$SQLITE_PREFIX|g" /etc/systemd/system/ascl-voice-agent.service
sudo sed -i "s|{{USER}}|$USER|g" /etc/systemd/system/ascl-voice-agent.service
sudo systemctl daemon-reload
sudo systemctl enable ascl-voice-agent.service

cat <<EOF

============================================================
Installation complete.

Next steps:
  1. Edit $APP_DIR/.env and set ASCL_ADMIN_TOKEN.
  2. Test manually:
       source $APP_DIR/.venv/bin/activate
       export LD_LIBRARY_PATH=$SQLITE_PREFIX/lib
       PYTHONPATH=$APP_DIR/src python -m ascl.main
  3. Start as a service:
       sudo systemctl start ascl-voice-agent
       journalctl -u ascl-voice-agent -f
============================================================
EOF
