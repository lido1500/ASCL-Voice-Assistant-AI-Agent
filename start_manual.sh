#!/bin/bash
set -e
cd "$(dirname "$0")"
sudo fuser -k 8080/tcp 2>/dev/null
sleep 2
source .venv/bin/activate
export PYTHONPATH=$PWD/src
export LD_LIBRARY_PATH=/opt/sqlite/lib:$LD_LIBRARY_PATH
exec ./run_ascl.sh
