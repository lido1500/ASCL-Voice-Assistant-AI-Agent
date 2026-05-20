#!/bin/bash
# ==============================================================================
# Phase B+ ablation: 2D matrix (verifier model size × rejection threshold)
#
# Cells (3 new + 1 already done):
#   verifier_v3_3b_t095  -- DONE in Phase B (existing ablation_verifier_v2)
#   verifier_v3_3b_t085  -- NEW: tune threshold on existing 3B verifier
#   verifier_v3_7b_t095  -- NEW: stronger verifier (Qwen-7B) at 0.95 threshold
#   verifier_v3_7b_t085  -- NEW: stronger verifier + tuning combined
#
# Each cell runs ~12-15 min. Total walkaway: ~50-60 min for the 3 new cells.
#
# Output naming pattern:
#   ablation_verifier_v3_<MODEL>_t<THRESHOLD>_<TIMESTAMP>
#
# Pre-flight: verifies Qwen-7B is pulled in Ollama before starting the long run.
# Cooldown: 60s between cells to let Jetson thermal headroom recover.
# ==============================================================================

set -u   # error on undefined vars but allow per-condition failures
REPO_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
cd "$REPO_ROOT" || { echo "FATAL: cannot cd to $REPO_ROOT"; exit 1; }

# shellcheck disable=SC1091
source activate_agent.sh 2>/dev/null || true

QUERY_FILE="$REPO_ROOT/eval/data/eval_queries.jsonl"
PRIMARY_LLM="${LLM_MODEL:-qwen2.5:7b-instruct-q4_K_M}"
VERIFIER_7B_MODEL="qwen2.5:7b-instruct-q4_K_M"   # Same as primary LLM for VRAM efficiency
VERIFIER_3B_MODEL="qwen2.5:3b"

# Ablation matrix (3 NEW conditions; cell ablation_verifier_v2_* already done)
# Format: tag|verifier_model|threshold
CONDITIONS=(
  "verifier_v3_3b_t085|${VERIFIER_3B_MODEL}|0.85"
  "verifier_v3_7b_t095|${VERIFIER_7B_MODEL}|0.95"
  "verifier_v3_7b_t085|${VERIFIER_7B_MODEL}|0.85"
)

log() {
  printf '[bplus %(%H:%M:%S)T] %s\n' -1 "$*"
}

# ------------------------------------------------------------------
# Pre-flight: verify Qwen-7B is available in Ollama
# ------------------------------------------------------------------

log "PRE-FLIGHT: verifying Ollama models"
log "  primary LLM   = ${PRIMARY_LLM}"
log "  verifier 3B   = ${VERIFIER_3B_MODEL}"
log "  verifier 7B   = ${VERIFIER_7B_MODEL}"

if ! curl -sf http://127.0.0.1:11434/api/tags > /tmp/bplus_ollama_tags.json; then
  log "FATAL: Ollama not responding at 127.0.0.1:11434"
  exit 2
fi

for m in "${PRIMARY_LLM}" "${VERIFIER_3B_MODEL}" "${VERIFIER_7B_MODEL}"; do
  if ! grep -q "\"name\":\"${m}\"" /tmp/bplus_ollama_tags.json; then
    log "FATAL: model not pulled: ${m}"
    log "  pull with:  ollama pull ${m}"
    exit 3
  fi
  log "  found: ${m}"
done

log "PRE-FLIGHT OK — all models available"
log ""

# Verify eval set has 90 queries
N=$(wc -l < "$QUERY_FILE")
if [ "$N" -ne 90 ]; then
  log "WARNING: expected 90 queries in $QUERY_FILE, found $N (continuing)"
fi

# Verify thermal headroom
if command -v nvidia-smi &>/dev/null; then
  T=$(nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits 2>/dev/null | head -1)
  if [ -n "$T" ] && [ "$T" -gt 75 ]; then
    log "WARNING: GPU temp ${T}°C is high. Consider waiting for cooldown."
    sleep 30
  fi
fi

# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

start_agent() {
  local verifier_model="$1"
  local threshold="$2"
  log "killing any running agent..."
  pkill -f 'ascl.main' 2>/dev/null
  pkill -f 'uvicorn' 2>/dev/null
  sleep 5

  log "starting agent with VERIFIER_MODEL=${verifier_model} VERIFIER_REJECTION_THRESHOLD=${threshold}"
  env \
    USE_VERIFIER=true \
    USE_PRIVACY=false \
    VERIFIER_MODEL="${verifier_model}" \
    VERIFIER_REJECTION_THRESHOLD="${threshold}" \
    "$REPO_ROOT/run_ascl.sh" api > /tmp/ascl_bplus.log 2>&1 &
  local agent_pid=$!
  log "agent pid=$agent_pid"

  log "waiting for /healthz (up to 240s)..."
  local i
  for i in $(seq 1 120); do
    sleep 2
    if curl -sf http://127.0.0.1:8080/healthz > /dev/null 2>&1; then
      log "healthz READY after $((i*2))s"
      # Confirm settings were honored
      grep "verifier_initialized_v3" /tmp/ascl_bplus.log | tail -1
      return 0
    fi
    if ! kill -0 "$agent_pid" 2>/dev/null; then
      log "FAILED: process died at $((i*2))s; last 30 lines:"
      tail -30 /tmp/ascl_bplus.log
      return 2
    fi
    printf "."
  done
  echo ""
  log "FAILED: healthz did not come up in 240s"
  tail -30 /tmp/ascl_bplus.log
  return 2
}

stop_agent() {
  pkill -f 'ascl.main' 2>/dev/null
  pkill -f 'uvicorn' 2>/dev/null
  sleep 5
}

cleanup_on_exit() {
  stop_agent
  pkill -f tegrastats 2>/dev/null
}
trap cleanup_on_exit EXIT INT TERM

mkdir -p "$REPO_ROOT/eval/results"

# ------------------------------------------------------------------
# Main loop
# ------------------------------------------------------------------

CELL_INDEX=0
N_CELLS=${#CONDITIONS[@]}

for cond in "${CONDITIONS[@]}"; do
  CELL_INDEX=$((CELL_INDEX + 1))
  IFS='|' read -r NAME VMODEL THRESH <<< "$cond"
  TAG="ablation_${NAME}"

  echo ""
  echo "========================================================================"
  log "CELL ${CELL_INDEX}/${N_CELLS}: ${NAME}"
  log "  verifier model = ${VMODEL}"
  log "  threshold      = ${THRESH}"
  log "  output tag     = ${TAG}"
  echo "========================================================================"

  # Cooldown between cells (skip on first)
  if [ "$CELL_INDEX" -gt 1 ]; then
    log "thermal cooldown 60s..."
    sleep 60
  fi

  log "STAGE_BEGIN: agent_start"
  if ! start_agent "$VMODEL" "$THRESH"; then
    log "STAGE_FAIL: agent_start — skipping cell"
    continue
  fi
  log "STAGE_END: agent_start"

  # Power monitoring
  TS=$(date -u +%Y%m%d-%H%M%S)
  POWER_LOG="/tmp/ascl_power_${TAG}_${TS}.log"
  if command -v tegrastats &>/dev/null; then
    tegrastats --interval 1000 --logfile "$POWER_LOG" &
    TEGRA_PID=$!
    sleep 2
  fi

  log "STAGE_BEGIN: run_eval (90 queries)"
  python3 "$REPO_ROOT/eval/scripts/run_eval.py" \
    --queries "$QUERY_FILE" \
    --api http://127.0.0.1:8080 \
    --model-tag "$TAG" \
    --out-root "$REPO_ROOT/eval/results"
  EVAL_RC=$?
  log "STAGE_END: run_eval (rc=$EVAL_RC)"

  if [ -n "${TEGRA_PID:-}" ]; then
    kill "$TEGRA_PID" 2>/dev/null
    wait "$TEGRA_PID" 2>/dev/null
    TEGRA_PID=""
  fi

  RESULTS_DIR=$(ls -1dt "$REPO_ROOT/eval/results/${TAG}_"* 2>/dev/null | head -n 1)
  if [ -z "$RESULTS_DIR" ]; then
    log "STAGE_FAIL: no results dir produced for $TAG — skipping judge"
    stop_agent
    continue
  fi
  log "results_dir=$RESULTS_DIR"

  if [ -f "$POWER_LOG" ]; then
    cp "$POWER_LOG" "$RESULTS_DIR/power.log"
  fi

  # Save the agent log for verifier decision-path analysis
  cp /tmp/ascl_bplus.log "$RESULTS_DIR/agent.log" 2>/dev/null || true

  log "STAGE_BEGIN: judge"
  python3 "$REPO_ROOT/eval/scripts/judge_results.py" \
    --results "$RESULTS_DIR/results.csv" \
    --queries "$QUERY_FILE" \
    --judge-model qwen2.5:3b \
    --ollama http://127.0.0.1:11434
  JUDGE_RC=$?
  log "STAGE_END: judge (rc=$JUDGE_RC)"

  log "STAGE_BEGIN: agent_stop"
  stop_agent
  log "STAGE_END: agent_stop"
done

# ------------------------------------------------------------------
# Per-cell summary
# ------------------------------------------------------------------

echo ""
echo "========================================================================"
log "PHASE B+ COMPLETE — Per-cell status"
echo "========================================================================"
for cond in "${CONDITIONS[@]}"; do
  IFS='|' read -r NAME VMODEL THRESH <<< "$cond"
  TAG="ablation_${NAME}"
  rdir=$(ls -1dt "$REPO_ROOT/eval/results/${TAG}_"* 2>/dev/null | head -n 1)
  if [ -n "$rdir" ] && [ -f "$rdir/results_judged.csv" ]; then
    echo "  ${NAME}  : OK  ($rdir)"
  elif [ -n "$rdir" ]; then
    echo "  ${NAME}  : eval done, judge missing  ($rdir)"
  else
    echo "  ${NAME}  : NOT RUN"
  fi
done

echo ""
log "NEXT STEPS:"
echo "  1. python3 eval/scripts/rescore_ablation_bplus.py"
echo "  2. python3 eval/scripts/figures_v4.py --out-dir paper/figures_v4"
echo "  3. paste rescore output to assistant for paper-narrative analysis"
