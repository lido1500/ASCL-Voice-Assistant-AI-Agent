#!/bin/bash
# ==============================================================================
# ASCL comparison runner v2 --- evaluates 3 models back-to-back.
# ==============================================================================
# This v2 fixes the v1 "set -e cascade" bug where a non-zero subprocess exit
# (often spurious, e.g. tegrastats trap killing an already-dead process) would
# kill the whole script after only one model.
#
# v2 design:
#   - NO `set -e`. Every subprocess return code is checked explicitly.
#   - Each major stage prints a STAGE_BEGIN / STAGE_END marker so we can
#     tell from the log exactly which step broke.
#   - One model failing does not abort the rest --- we report and continue.
#
# Usage: ./eval/scripts/run_comparison.sh
# ==============================================================================

REPO_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
cd "$REPO_ROOT" || { echo "FATAL: cannot cd to $REPO_ROOT"; exit 1; }

# shellcheck disable=SC1091
source activate_agent.sh 2>/dev/null || true

MODELS=(
  "qwen2.5:7b-instruct-q4_K_M|qwen7b"
  "aya-expanse:8b|aya8b"
  "qwen2.5:3b|qwen3b"
)

# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

log() {
  printf '[run %(%H:%M:%S)T] %s\n' -1 "$*"
}

start_agent() {
  local model="$1"
  log "setting LLM_MODEL=$model in .env"
  sed -i "s|^LLM_MODEL=.*|LLM_MODEL=$model|" "$REPO_ROOT/.env" || {
    log "FATAL: could not edit .env"; return 1;
  }
  grep "^LLM_MODEL=" "$REPO_ROOT/.env"

  log "killing any running agent..."
  pkill -f 'ascl.main' 2>/dev/null
  sleep 3

  log "starting agent (API-only)..."
  "$REPO_ROOT/run_ascl.sh" api > /tmp/ascl_comparison.log 2>&1 &
  local agent_pid=$!
  log "agent pid=$agent_pid"

  # Wait up to 180s for healthz.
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
  tail -n 30 /tmp/ascl_comparison.log
  return 2
}

stop_agent() {
  pkill -f 'ascl.main' 2>/dev/null
  sleep 3
}

# Cleanup on Ctrl+C or any exit.
cleanup_on_exit() {
  stop_agent
  pkill -f tegrastats 2>/dev/null
}
trap cleanup_on_exit EXIT INT TERM

# -----------------------------------------------------------------------
# Sanity checks
# -----------------------------------------------------------------------

if [ ! -f "$REPO_ROOT/eval/data/eval_queries.jsonl" ]; then
  echo "FATAL: eval/data/eval_queries.jsonl not found at $REPO_ROOT"
  exit 1
fi
mkdir -p "$REPO_ROOT/eval/results"

# -----------------------------------------------------------------------
# Per-model runner. Returns 0 on full success, non-zero on any stage fail
# (but we record both successes and failures and continue to the next model).
# -----------------------------------------------------------------------

run_one_model() {
  local model="$1"
  local tag="$2"

  echo ""
  echo "================================================================"
  echo "  MODEL: $model   TAG: $tag"
  echo "================================================================"

  log "STAGE_BEGIN: agent_start"
  start_agent "$model"
  local rc=$?
  if [ $rc -ne 0 ]; then
    log "STAGE_FAIL: agent_start (rc=$rc) - skipping this model"
    return 1
  fi
  log "STAGE_END: agent_start"

  # ---------- Stage: tegrastats power capture -------------------------
  local power_log=""
  local tegra_pid=""
  if command -v tegrastats &>/dev/null; then
    log "STAGE_BEGIN: power_capture_start"
    power_log="/tmp/ascl_power_${tag}_$(date -u +%Y%m%d-%H%M%S).log"
    tegrastats --interval 1000 --logfile "$power_log" &
    tegra_pid=$!
    log "tegrastats pid=$tegra_pid -> $power_log"
    sleep 2
    log "STAGE_END: power_capture_start"
  fi

  # ---------- Stage: run eval ----------------------------------------
  log "STAGE_BEGIN: run_eval"
  python3 "$REPO_ROOT/eval/scripts/run_eval.py" \
    --queries "$REPO_ROOT/eval/data/eval_queries.jsonl" \
    --api http://127.0.0.1:8080 \
    --model-tag "$tag" \
    --out-root "$REPO_ROOT/eval/results"
  local eval_rc=$?
  log "STAGE_END: run_eval (rc=$eval_rc)"

  # ---------- Stage: stop tegrastats and copy log ---------------------
  if [ -n "$tegra_pid" ]; then
    log "STAGE_BEGIN: power_capture_stop"
    kill "$tegra_pid" 2>/dev/null
    wait "$tegra_pid" 2>/dev/null
    log "STAGE_END: power_capture_stop"
  fi

  # ---------- Stage: find results directory ---------------------------
  log "STAGE_BEGIN: find_results"
  local results_dir
  results_dir=$(ls -1dt "$REPO_ROOT/eval/results/${tag}_"* 2>/dev/null | head -n 1)
  if [ -z "$results_dir" ]; then
    log "STAGE_FAIL: find_results - no eval results dir for tag=$tag"
    stop_agent
    return 2
  fi
  log "results_dir=$results_dir"
  log "STAGE_END: find_results"

  # ---------- Stage: copy power log + summarize -----------------------
  if [ -n "$power_log" ] && [ -f "$power_log" ]; then
    log "STAGE_BEGIN: power_summarize"
    cp "$power_log" "$results_dir/power.log"
    python3 - "$results_dir" <<'PYEOF'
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
    m = re.search(r"VDD_IN\s+(\d+)mW", line) or re.search(r"POM_5V_IN\s+(\d+)/", line)
    if m:
        vdd.append(int(m.group(1)))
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
    log "STAGE_END: power_summarize"
  fi

  # ---------- Stage: judge ---------------------------------------------
  log "STAGE_BEGIN: judge"
  python3 "$REPO_ROOT/eval/scripts/judge_results.py" \
    --results "$results_dir/results.csv" \
    --queries "$REPO_ROOT/eval/data/eval_queries.jsonl" \
    --judge-model qwen2.5:3b \
    --ollama http://127.0.0.1:11434
  local judge_rc=$?
  log "STAGE_END: judge (rc=$judge_rc)"

  # ---------- Stop agent before next model -----------------------------
  log "STAGE_BEGIN: agent_stop"
  stop_agent
  log "STAGE_END: agent_stop"

  return 0
}

# -----------------------------------------------------------------------
# Loop over models
# -----------------------------------------------------------------------

declare -A RESULTS_BY_TAG

for pair in "${MODELS[@]}"; do
  IFS='|' read -r MODEL TAG <<< "$pair"
  run_one_model "$MODEL" "$TAG"
  rc=$?
  RESULTS_BY_TAG[$TAG]=$rc
  if [ $rc -ne 0 ]; then
    log "model $TAG returned rc=$rc - moving on to next model"
  fi
done

# -----------------------------------------------------------------------
# Restore primary model
# -----------------------------------------------------------------------

log "restoring LLM_MODEL=qwen2.5:7b-instruct-q4_K_M in .env"
sed -i "s|^LLM_MODEL=.*|LLM_MODEL=qwen2.5:7b-instruct-q4_K_M|" "$REPO_ROOT/.env"
grep "^LLM_MODEL=" "$REPO_ROOT/.env"

# -----------------------------------------------------------------------
# Per-model status
# -----------------------------------------------------------------------

echo ""
echo "================================================================"
echo "  PER-MODEL STAGE STATUS"
echo "================================================================"
for tag in qwen7b aya8b qwen3b; do
  rc=${RESULTS_BY_TAG[$tag]:-not-run}
  echo "  $tag : rc=$rc"
done

# -----------------------------------------------------------------------
# Side-by-side comparison table
# -----------------------------------------------------------------------

echo ""
echo "================================================================"
echo "  FINAL COMPARISON TABLE"
echo "================================================================"

python3 - <<'PY'
from pathlib import Path
import re

results_root = Path("eval/results")
if not results_root.exists():
    print("(no results directory)")
    raise SystemExit(0)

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
    drift = {}
    m = re.search(r"## Drift distribution[^|]*?\| Drift mode \| Count \|\n\|[-\s|]+\n((?:\|.*\n)+)",
                  content, re.DOTALL)
    if m:
        for row in m.group(1).strip().split("\n"):
            parts = [p.strip() for p in row.strip("|").split("|")]
            if len(parts) == 2:
                drift[parts[0]] = parts[1]
    stats["drift"] = drift
    return stats

tags = [("qwen7b", "qwen2.5:7b"), ("aya8b", "aya-expanse:8b"), ("qwen3b", "qwen2.5:3b")]
rows = [(tag, label, parse_summary(latest(tag))) for tag, label in tags]

headers = ["Metric"] + [r[1] for r in rows]
print("| " + " | ".join(headers) + " |")
print("|" + "|".join([" --- "] * len(headers)) + "|")

def emit(metric, key):
    vals = [r[2].get(key, "-") for r in rows]
    print(f"| {metric} | " + " | ".join(vals) + " |")

emit("Overall correct",              "overall")
emit("Language adherence (in-scope)", "lang_adh")
emit("OOS refusal recall",           "refusal")
emit("Mean keyword hit rate",        "khr")
emit("Hallucination rate",           "halluc")
emit("Completeness",                 "completeness")
emit("Latency mean (ms)",            "lat_mean")
emit("Latency p50 (ms)",             "lat_p50")
emit("Latency p95 (ms)",             "lat_p95")
emit("VDD mean/peak (mW)",           "power_mean")
emit("CPU temp mean/peak (degC)",    "cpu_temp")

print()
print("### Drift distribution (in-scope queries)")
print()
print("| Drift mode | " + " | ".join(r[1] for r in rows) + " |")
print("|" + "|".join([" --- "] * (len(rows) + 1)) + "|")
for mode in ("none", "pure", "hedging", "translation", "other"):
    vals = [r[2].get("drift", {}).get(mode, "-") for r in rows]
    print(f"| {mode} | " + " | ".join(vals) + " |")
PY

echo ""
log "comparison complete"
