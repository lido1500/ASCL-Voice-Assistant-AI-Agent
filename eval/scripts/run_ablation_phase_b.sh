#!/bin/bash
# ==============================================================================
# Partial ablation re-run for Phase B: only +verifier and +both conditions.
#
# Why partial: the +baseline and +privacy conditions don't use the verifier,
# so their results from Phase A are still valid. We only re-run conditions
# that are affected by:
#   1. The streaming empty-answer bug fix (agent v4)
#   2. The relaxed verifier prompt (verifier v2)
#   3. The new rejection threshold (default 0.7)
#
# Estimated duration: 2 conditions x ~12 min = ~25 min total.
#
# OUTPUT NAMING: Uses _v2 suffix to keep Phase A results intact.
#   ablation_verifier_v2_<timestamp>
#   ablation_both_v2_<timestamp>
#
# Usage:
#   ./eval/scripts/run_ablation_phase_b.sh
# ==============================================================================

REPO_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
cd "$REPO_ROOT" || { echo "FATAL: cannot cd to $REPO_ROOT"; exit 1; }

# shellcheck disable=SC1091
source activate_agent.sh 2>/dev/null || true

QUERY_FILE="$REPO_ROOT/eval/data/eval_queries.jsonl"

# Verify the eval set has 90 queries (privacy queries already merged in Phase A).
N=$(wc -l < "$QUERY_FILE")
if [ "$N" -ne 90 ]; then
  echo "WARNING: expected 90 queries in $QUERY_FILE, found $N"
  echo "(continuing anyway — but verify privacy queries are merged)"
fi

# Phase B re-runs only the conditions affected by the verifier changes.
CONDITIONS=(
  "verifier_v2|true|false"
  "both_v2|true|true"
)

log() {
  printf '[ablation_b %(%H:%M:%S)T] %s\n' -1 "$*"
}

start_agent() {
  local use_v="$1"
  local use_p="$2"
  log "killing any running agent..."
  pkill -f 'ascl.main' 2>/dev/null
  sleep 3

  log "starting agent with USE_VERIFIER=$use_v  USE_PRIVACY=$use_p ..."
  env USE_VERIFIER="$use_v" USE_PRIVACY="$use_p" \
    "$REPO_ROOT/run_ascl.sh" api > /tmp/ascl_phase_b.log 2>&1 &
  local agent_pid=$!
  log "agent pid=$agent_pid"

  log "waiting for healthz (up to 180s)..."
  local i
  for i in $(seq 1 90); do
    sleep 2
    if curl -sf http://127.0.0.1:8080/healthz > /dev/null 2>&1; then
      log "healthz READY after ${i}*2s"
      return 0
    fi
    printf "."
  done
  echo ""
  log "FAILED: healthz did not come up. Last 30 lines of agent log:"
  tail -n 30 /tmp/ascl_phase_b.log
  return 2
}

stop_agent() {
  pkill -f 'ascl.main' 2>/dev/null
  sleep 3
}

cleanup_on_exit() {
  stop_agent
  pkill -f tegrastats 2>/dev/null
}
trap cleanup_on_exit EXIT INT TERM

mkdir -p "$REPO_ROOT/eval/results"

for cond in "${CONDITIONS[@]}"; do
  IFS='|' read -r NAME USE_V USE_P <<< "$cond"
  TAG="ablation_${NAME}"
  echo ""
  echo "================================================================"
  echo "  CONDITION: $NAME  (USE_VERIFIER=$USE_V  USE_PRIVACY=$USE_P)"
  echo "  Output tag: $TAG  (suffix _v2 keeps Phase A results intact)"
  echo "================================================================"

  log "STAGE_BEGIN: agent_start ($NAME)"
  start_agent "$USE_V" "$USE_P"
  rc=$?
  if [ $rc -ne 0 ]; then
    log "STAGE_FAIL: agent_start (rc=$rc) - skipping"
    continue
  fi
  log "STAGE_END: agent_start"

  TS=$(date -u +%Y%m%d-%H%M%S)
  POWER_LOG="/tmp/ascl_power_${TAG}_${TS}.log"
  if command -v tegrastats &>/dev/null; then
    tegrastats --interval 1000 --logfile "$POWER_LOG" &
    TEGRA_PID=$!
    sleep 2
  fi

  log "STAGE_BEGIN: run_eval"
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
    log "STAGE_FAIL: no results directory produced for $TAG"
    stop_agent
    continue
  fi
  log "results_dir=$RESULTS_DIR"

  if [ -f "$POWER_LOG" ]; then
    cp "$POWER_LOG" "$RESULTS_DIR/power.log"
  fi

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

# -----------------------------------------------------------------------
# Per-condition status
# -----------------------------------------------------------------------
echo ""
echo "================================================================"
echo "  PHASE B PER-CONDITION STATUS"
echo "================================================================"
for cond in "${CONDITIONS[@]}"; do
  IFS='|' read -r NAME USE_V USE_P <<< "$cond"
  TAG="ablation_${NAME}"
  rdir=$(ls -1dt "$REPO_ROOT/eval/results/${TAG}_"* 2>/dev/null | head -n 1)
  if [ -n "$rdir" ] && [ -f "$rdir/results_judged.csv" ]; then
    echo "  $NAME : OK ($rdir)"
  elif [ -n "$rdir" ]; then
    echo "  $NAME : eval done, judge missing ($rdir)"
  else
    echo "  $NAME : NOT RUN"
  fi
done

echo ""
log "Phase B partial ablation complete"
echo ""
echo "NEXT: Run rescore_ablation_v2.py to see Phase A vs Phase B comparison:"
echo "  python3 eval/scripts/rescore_ablation_v2.py"
echo ""
echo "Then regenerate figures:"
echo "  python3 eval/scripts/figures_v3.py --out-dir paper/figures_v3"
