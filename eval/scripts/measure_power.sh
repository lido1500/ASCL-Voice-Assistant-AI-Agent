#!/bin/bash
# Wrap an evaluation run with tegrastats power measurement.
# Produces results/<tag>/power.log with time-series power/thermal data.
#
# Usage:
#   ./scripts/measure_power.sh <model_tag> [additional args to run_eval.py]
#
# Example:
#   ./scripts/measure_power.sh qwen7b --api http://127.0.0.1:8080

set -e
REPO_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
cd "$REPO_ROOT"

MODEL_TAG="${1:-unknown}"
shift || true

if ! command -v tegrastats &>/dev/null; then
  echo "[power] tegrastats not found. Skipping power measurement."
  echo "[power] (Running eval without power data.)"
  python3 eval/scripts/run_eval.py --model-tag "$MODEL_TAG" "$@"
  exit 0
fi

TS=$(date -u +%Y%m%d-%H%M%S)
POWER_LOG="/tmp/ascl_power_${MODEL_TAG}_${TS}.log"

echo "[power] starting tegrastats -> $POWER_LOG"
tegrastats --interval 1000 --logfile "$POWER_LOG" &
TEGRA_PID=$!
trap "kill $TEGRA_PID 2>/dev/null; wait 2>/dev/null" EXIT

# Give tegrastats a moment to capture a baseline.
sleep 3

# Run eval.
python3 eval/scripts/run_eval.py --model-tag "$MODEL_TAG" "$@"

# Let tegrastats capture a few more seconds after eval finishes.
sleep 3
kill $TEGRA_PID 2>/dev/null || true
wait 2>/dev/null || true

# Copy power log into the results directory. The run_eval.py script uses
# timestamp-based directory naming; find the most recent one matching the
# model tag.
RESULTS_DIR=$(ls -1dt eval/results/${MODEL_TAG}_* 2>/dev/null | head -n 1)
if [ -n "$RESULTS_DIR" ]; then
  cp "$POWER_LOG" "$RESULTS_DIR/power.log"
  echo "[power] copied power log to $RESULTS_DIR/power.log"

  # Compute basic power stats.
  python3 - <<PYEOF
import re
from pathlib import Path

path = Path("$RESULTS_DIR/power.log")
if not path.exists():
    exit(0)

vdd_cpu_vals = []
vdd_gpu_vals = []
vdd_total_vals = []
cpu_pct = []
thermal = []

# Parse a typical tegrastats line. Format varies by JetPack version.
# On JP 5.x:
# 04-23-2025 10:00:00 RAM 3500/62841MB ... CPU [5%@2202,off,...] ... GR3D_FREQ 0% ...
# VDD_CPU_CV_GPU_SOC 4950mW/4900mW ... or similar.
# We do a loose regex.
for line in path.read_text(errors="replace").splitlines():
    # Average all CPU cores percentages.
    m_cpu = re.search(r"CPU \[([^\]]+)\]", line)
    if m_cpu:
        nums = re.findall(r"(\d+)%", m_cpu.group(1))
        if nums:
            cpu_pct.append(sum(int(n) for n in nums) / len(nums))
    # VDD total (power).
    m_pw = re.search(r"VDD_IN\s+(\d+)mW", line)
    if m_pw:
        vdd_total_vals.append(int(m_pw.group(1)))
    else:
        # JP 5.1 alternative format: POM_5V_IN 1234/2000
        m_pw2 = re.search(r"POM_5V_IN\s+(\d+)/", line)
        if m_pw2:
            vdd_total_vals.append(int(m_pw2.group(1)))
    # Thermal.
    m_th = re.search(r"CPU@([\d.]+)C", line)
    if m_th:
        thermal.append(float(m_th.group(1)))

def stat(xs, label, unit=""):
    if not xs:
        return f"| {label} | (no samples) |"
    mean = sum(xs) / len(xs)
    peak = max(xs)
    return f"| {label} (mean/peak) | {mean:.0f} / {peak:.0f} {unit} |"

summary = Path("$RESULTS_DIR/summary.md")
with summary.open("a", encoding="utf-8") as f:
    f.write("\n## Power & Thermal (tegrastats, 1s interval)\n\n")
    f.write("| Metric | Value |\n|---|---|\n")
    f.write(stat(vdd_total_vals, "VDD total", "mW") + "\n")
    f.write(stat(cpu_pct, "CPU utilization", "%") + "\n")
    f.write(stat(thermal, "CPU temperature", "degC") + "\n")

print(f"[power] summary updated for $RESULTS_DIR")
PYEOF
else
  echo "[power] WARNING: could not find results directory matching $MODEL_TAG"
fi
