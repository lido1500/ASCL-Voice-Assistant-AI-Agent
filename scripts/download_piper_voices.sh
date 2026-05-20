#!/usr/bin/env bash
# Download the ONNX voice files required by ASCL.
set -euo pipefail

VOICES_DIR="${PIPER_VOICES_DIR:-/opt/piper/voices}"
BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main"

mkdir -p "$VOICES_DIR"
cd "$VOICES_DIR"

download() {
    local path="$1"
    local name
    name="$(basename "$path")"
    if [ -f "$name" ]; then
        echo ">> Already present: $name"
        return
    fi
    echo ">> Downloading $name"
    wget --quiet --show-progress -O "$name" "${BASE}/${path}"
}

# Arabic --- Jordanian Kareem, medium quality
download "ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx"
download "ar/ar_JO/kareem/medium/ar_JO-kareem-medium.onnx.json"

# English --- US Lessac, medium quality
download "en/en_US/lessac/medium/en_US-lessac-medium.onnx"
download "en/en_US/lessac/medium/en_US-lessac-medium.onnx.json"

echo ">> Piper voices installed in $VOICES_DIR"
