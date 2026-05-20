#!/bin/bash
# ==============================================================================
# ASCL ablation study runner --- 4 conditions on the locked Qwen-7B baseline.
# ==============================================================================
# Conditions:
#   baseline   : USE_VERIFIER=false USE_PRIVACY=false
#   verifier   : USE_VERIFIER=true  USE_PRIVACY=false
#   privacy    : USE_VERIFIER=false USE_PRIVACY=true
#   both       : USE_VERIFIER=true  USE_PRIVACY=true
#
# For each condition:
#   1. Set env flags
#   2. Restart agent
#   3. Wait for /healthz
#   4. Run the same 80-query eval set
#   5. Run LLM-as-judge
#   6. Capture power data
#
# After all 4 conditions, prints a 4-row comparison table mapped to Paper Table 7.
#
# Estimated duration: 4 * (~7-8 min eval + ~3-4 min judge) = 40-50 min total.
#
# Usage:
#   ./eval/scripts/run_ablation.sh [--quick]
#     --quick : run only first 30 queries (10 EN + 10 AR + 10 OOS) for fast smoke
# ==============================================================================

REPO_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
cd "$REPO_ROOT" || { echo "FATAL: cannot cd to $REPO_ROOT"; exit 1; }

# shellcheck disable=SC1091
source activate_agent.sh 2>/dev/null || true

QUICK=0
if [ "${1:-}" = "--quick" ]; then
  QUICK=1
fi

# Use main 80-query set unless --quick.
if [ $QUICK -eq 1 ]; then
  QUERY_FILE="/tmp/ablation_quick_queries.jsonl"
  awk 'NR<=10 || (NR>=26 && NR<=35) || (NR>=51 && NR<=60)' \
    "$REPO_ROOT/eval/data/eval_queries.jsonl" > "$QUERY_FILE"
  echo "[ablation] QUICK mode: $(wc -l < "$QUERY_FILE") queries"
else
  QUERY_FILE="$REPO_ROOT/eval/data/eval_queries.jsonl"
fi

# 4 ablation conditions.
CONDITIONS=(
  "baseline|false|false"
  "verifier|true|false"
  "privacy|false|true"
  "both|true|true"
)

log() {
  printf '[ablation %(%H:%M:%S)T] %s\n' -1 "$*"
}

start_agent() {
  local use_v="$1"
  local use_p="$2"
  log "killing any running agent..."
  pkill -f 'ascl.main' 2>/dev/null
  sleep 3

  # Pass toggles via environment for the launched agent.
  log "starting agent with USE_VERIFIER=$use_v  USE_PRIVACY=$use_p ..."
  env USE_VERIFIER="$use_v" USE_PRIVACY="$use_p" \
    "$REPO_ROOT/run_ascl.sh" api > /tmp/ascl_ablation.log 2>&1 &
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
  tail -n 30 /tmp/ascl_ablation.log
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

# -----------------------------------------------------------------------
# Loop over ablation conditions
# -----------------------------------------------------------------------

for cond in "${CONDITIONS[@]}"; do
  IFS='|' read -r NAME USE_V USE_P <<< "$cond"
  TAG="ablation_${NAME}"
  echo ""
  echo "================================================================"
  echo "  CONDITION: $NAME  (USE_VERIFIER=$USE_V  USE_PRIVACY=$USE_P)"
  echo "================================================================"

  log "STAGE_BEGIN: agent_start ($NAME)"
  start_agent "$USE_V" "$USE_P"
  rc=$?
  if [ $rc -ne 0 ]; then
    log "STAGE_FAIL: agent_start (rc=$rc) - skipping this condition"
    continue
  fi
  log "STAGE_END: agent_start"

  # Power capture
  TS=$(date -u +%Y%m%d-%H%M%S)
  POWER_LOG="/tmp/ascl_power_${TAG}_${TS}.log"
  if command -v tegrastats &>/dev/null; then
    log "STAGE_BEGIN: power_capture"
    tegrastats --interval 1000 --logfile "$POWER_LOG" &
    TEGRA_PID=$!
    sleep 2
    log "STAGE_END: power_capture (pid=$TEGRA_PID)"
  fi

  # Run eval
  log "STAGE_BEGIN: run_eval"
  python3 "$REPO_ROOT/eval/scripts/run_eval.py" \
    --queries "$QUERY_FILE" \
    --api http://127.0.0.1:8080 \
    --model-tag "$TAG" \
    --out-root "$REPO_ROOT/eval/results"
  EVAL_RC=$?
  log "STAGE_END: run_eval (rc=$EVAL_RC)"

  # Stop power capture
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

  # Power log copy + summary
  if [ -f "$POWER_LOG" ]; then
    cp "$POWER_LOG" "$RESULTS_DIR/power.log"
    python3 - "$RESULTS_DIR" <<'PYEOF'
import re, sys
from pathlib import Path
results_dir = Path(sys.argv[1])
log = results_dir / "power.log"
if not log.exists():
    sys.exit(0)
vdd, cpu_pct, therm = [], [], []
for line in log.read_text(errors="replace").splitlines():
    m = re.search(r"CPU \[([^\]]+)\]", line)
    if m:
        nums = re.findall(r"(\d+)%", m.group(1))
        if nums:
            cpu_pct.append(sum(int(n) for n in nums) / len(nums))
    # JetPack 5.x VDD formats (any of these may appear).
    for pat in [r"VDD_IN\s+(\d+)mW",
                r"POM_5V_IN\s+(\d+)/",
                r"VDD_CPU_CV\s+(\d+)mW",
                r"VDD_GPU_SOC\s+(\d+)mW"]:
        m = re.search(pat, line)
        if m:
            vdd.append(int(m.group(1)))
            break
    m = re.search(r"CPU@([\d.]+)C", line)
    if m:
        therm.append(float(m.group(1)))

def stat(xs, label, unit=""):
    if not xs:
        return f"| {label} | (no samples) |"
    return f"| {label} (mean/peak) | {sum(xs)/len(xs):.0f} / {max(xs):.0f} {unit} |"

with (results_dir / "summary.md").open("a", encoding="utf-8") as f:
    f.write("\n## Power & Thermal (tegrastats, 1s interval)\n\n")
    f.write("| Metric | Value |\n|---|---|\n")
    f.write(stat(vdd, "VDD total", "mW") + "\n")
    f.write(stat(cpu_pct, "CPU utilization", "%") + "\n")
    f.write(stat(therm, "CPU temperature", "degC") + "\n")
print(f"[power] summary updated for {results_dir}")
PYEOF
  fi

  # Judge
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
echo "  PER-CONDITION STATUS"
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

# -----------------------------------------------------------------------
# Final ablation comparison table
# -----------------------------------------------------------------------

echo ""
echo "================================================================"
echo "  FINAL ABLATION TABLE (Paper Table 7)"
echo "================================================================"

python3 - <<'PY'
from pathlib import Path
import re

results_root = Path("eval/results")

def latest(tag):
    dirs = sorted(results_root.glob(f"{tag}_*"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return dirs[0] if dirs else None

def parse_summary(d):
    if not d or not (d / "summary.md").exists():
        return {}
    content = (d / "summary.md").read_text(encoding="utf-8")
    stats = {}
    patterns = {
        "overall":     r"Overall correct\s*\|\s*\d+/\d+ = ([\d.]+%)",
        "lang_adh":    r"Language adherence[^|]*\|\s*\d+/\d+ = ([\d.]+%)",
        "refusal":     r"OOS refusal recall\s*\|\s*\d+/\d+ = ([\d.]+%)",
        "khr":         r"Mean keyword hit rate[^|]*\|\s*([\d.]+%)",
        "lat_mean":    r"Mean\s*\|\s*(\d+)",
        "lat_p50":     r"p50\s*\|\s*(\d+)",
        "lat_p95":     r"p95\s*\|\s*(\d+)",
        "halluc":      r"Hallucination rate[^|]*\|\s*\d+/\d+ = ([\d.]+%)",
        "completeness":r"Mean completeness\s*\|\s*([\d.]+%)",
        "power_mean":  r"VDD total[^|]*\|\s*(\d+) / (\d+) mW",
        "cpu_temp":    r"CPU temperature[^|]*\|\s*([\d./]+)\s*degC",
    }
    for k, pat in patterns.items():
        m = re.search(pat, content)
        if m:
            stats[k] = m.group(1) if m.lastindex == 1 else " / ".join(m.groups()) + " mW"
    return stats

conditions = [
    ("ablation_baseline", "baseline"),
    ("ablation_verifier", "+verifier"),
    ("ablation_privacy",  "+privacy"),
    ("ablation_both",     "verifier+privacy"),
]
rows = [(tag, label, parse_summary(latest(tag))) for tag, label in conditions]

headers = ["Metric"] + [r[1] for r in rows]
print("| " + " | ".join(headers) + " |")
print("|" + "|".join([" --- "] * len(headers)) + "|")

def emit(metric, key):
    vals = [r[2].get(key, "-") for r in rows]
    print(f"| {metric} | " + " | ".join(vals) + " |")

emit("Overall correct",              "overall")
emit("Language adherence (in-scope)", "lang_adh")
emit("OOS refusal recall",           "refusal")
emit("Hallucination rate",           "halluc")
emit("Mean completeness",            "completeness")
emit("Mean keyword hit rate",        "khr")
emit("Latency mean (ms)",            "lat_mean")
emit("Latency p50 (ms)",             "lat_p50")
emit("Latency p95 (ms)",             "lat_p95")
emit("VDD mean/peak (mW)",           "power_mean")
emit("CPU temp mean/peak (degC)",    "cpu_temp")

print()
print("KEY RESEARCH QUESTIONS:")
print("  Q1: Does verifier reduce hallucination?  Compare baseline vs +verifier rows.")
print("  Q2: What is the latency cost of verifier? Compare baseline vs +verifier latency.")
print("  Q3: Does privacy filter affect correctness? Compare baseline vs +privacy.")
print("  Q4: Are the mitigations complementary or conflicting? Compare baseline vs both.")
PY

echo ""
log "ablation study complete"
