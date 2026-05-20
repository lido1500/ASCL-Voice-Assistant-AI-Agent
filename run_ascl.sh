#!/bin/bash
# ==============================================================================
# ASCL Voice Agent --- production launcher
# ==============================================================================
# Usage:
#   ./run_ascl.sh              # run the full agent (API + voice loop)
#   ./run_ascl.sh voice        # run the standalone voice chat test
#   ./run_ascl.sh api          # run API-only (disables voice loop)
#   ./run_ascl.sh health       # run healthcheck against a running agent
# ==============================================================================

set -e

# Resolve script location so we can cd to the repo root regardless of caller.
SCRIPT_DIR="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
cd "$SCRIPT_DIR"

# Environment activation.
if [ ! -f .venv/bin/activate ]; then
  echo "[run_ascl] ERROR: .venv not found. Create it with: python3 -m venv .venv"
  exit 1
fi
# shellcheck source=/dev/null
source .venv/bin/activate

# Required environment variables.
export PYTHONPATH="$SCRIPT_DIR/src"
export LD_LIBRARY_PATH="/opt/sqlite/lib:${LD_LIBRARY_PATH:-}"
export LD_PRELOAD="/usr/lib/aarch64-linux-gnu/libgomp.so.1"
export TOKENIZERS_PARALLELISM=false
export ANONYMIZED_TELEMETRY=False
export CHROMA_TELEMETRY_IMPL=none

# --- Load .env so settings, verifier, and device overrides take effect ---
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

MODE="${1:-agent}"

case "$MODE" in
  agent)
    echo "[run_ascl] starting full agent (API + voice loop)..."
    echo "[run_ascl] expect startup to take 30-45 seconds."
    echo "[run_ascl] WATCH for line: 'voice: LOOP IS LIVE --- say something to the mic'"
    echo "[run_ascl] that means voice is ready. Until then, be patient."
    echo "----------------------------------------------------------------------"
    exec python -m ascl.main
    ;;
  voice)
    echo "[run_ascl] starting standalone voice test..."
    echo "[run_ascl] this bypasses the HTTP API and just does mic -> STT -> LLM -> TTS."
    echo "[run_ascl] wait for 'SPOKE GREETING --- speak your question now' before talking."
    echo "----------------------------------------------------------------------"
    exec python scripts/voice_chat.py
    ;;
  api)
    echo "[run_ascl] starting API-only (voice loop disabled)..."
    export ENABLE_VOICE_LOOP=false
    exec python -m ascl.main
    ;;
  health)
    PORT="${ASCL_PORT:-8080}"
    echo "[run_ascl] checking http://127.0.0.1:$PORT/healthz ..."
    curl -s "http://127.0.0.1:$PORT/healthz" | python3 -m json.tool
    ;;
  *)
    echo "Usage: $0 [agent|voice|api|health]"
    exit 2
    ;;
esac
