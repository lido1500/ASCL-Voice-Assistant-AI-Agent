#!/bin/bash
cd "$(dirname "$(readlink -f "$0")")"
source .venv/bin/activate
export PYTHONPATH="$PWD/src"
export LD_LIBRARY_PATH="/opt/sqlite/lib:$LD_LIBRARY_PATH"
export LD_PRELOAD="/usr/lib/aarch64-linux-gnu/libgomp.so.1"
echo "ASCL env ready. python -> $(which python)"
export TOKENIZERS_PARALLELISM=false
