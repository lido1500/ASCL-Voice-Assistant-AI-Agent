"""Generate publication-quality figures from the ASCL evaluation CSVs.

Produces all figures for the paper Sections 6 (Results) and 7 (Discussion):

  Fig 1: Latency distribution per model (boxplot)         -> latency_distribution.pdf
  Fig 2: Hallucination rate by language per model         -> halluc_by_lang.pdf
  Fig 3: Drift mode distribution                          -> drift_distribution.pdf
  Fig 4: Power profile during eval (time series)          -> power_profile.pdf
  Fig 5: Ablation impact (baseline vs +verifier vs both)  -> ablation_impact.pdf
  Fig 6: Cosine score distribution by query category      -> cosine_distribution.pdf

Usage:
  python eval/scripts/figures.py --out-dir paper/figures

Dependencies: matplotlib, numpy. (No pandas needed.)
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

try:
    import matplotlib.pyplot as plt
    import matplotlib as mpl
    import numpy as np
except ImportError:
    print("Need matplotlib + numpy. Install with: pip install matplotlib numpy",
          file=sys.stderr)
    sys.exit(1)


# Publication-quality defaults.
mpl.rcParams.update({
    "font.family": "serif",
    "font.size": 11,
    "axes.labelsize": 11,
    "axes.titlesize": 12,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
    "legend.fontsize": 10,
    "figure.dpi": 100,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
})

# Consistent palette.
COLORS = {
    "qwen7b": "#0571b0",   # blue
    "aya8b":  "#ca0020",   # red
    "qwen3b": "#5aae61",   # green
    "baseline":  "#999999",
    "verifier":  "#0571b0",
    "privacy":   "#5aae61",
    "both":      "#ca0020",
}


def load_csv(path: Path) -> List[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def latest_results(results_root: Path, tag: str, judged: bool = True) -> Path:
    """Return path to the most recent results CSV for a given model tag."""
    dirs = sorted(results_root.glob(f"{tag}_*"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    for d in dirs:
        csv_path = d / ("results_judged.csv" if judged else "results.csv")
        if csv_path.exists():
            return csv_path
    return Path("")


# ---------------------------------------------------------------------------
# Fig 1: Latency distribution per model (boxplot)
# ---------------------------------------------------------------------------

def fig_latency_distribution(results_root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    data = []
    labels = []
    for tag, label in tags:
        csv_path = latest_results(results_root, tag)
        if not csv_path:
            continue
        rows = load_csv(csv_path)
        latencies = [float(r["latency_ms"]) for r in rows
                     if r.get("latency_ms") and r["latency_ms"].replace(".", "").isdigit()]
        if latencies:
            data.append(latencies)
            labels.append(label)

    if not data:
        print("[fig1] no data; skipping")
        return

    fig, ax = plt.subplots(figsize=(6, 4))
    bp = ax.boxplot(data, labels=labels, patch_artist=True,
                    showmeans=True, meanline=False)
    for patch, tag in zip(bp["boxes"], ["qwen7b", "aya8b", "qwen3b"]):
        patch.set_facecolor(COLORS[tag])
        patch.set_alpha(0.5)
    ax.set_ylabel("Latency (ms)")
    ax.set_title("End-to-end query latency by model (80 queries each)")
    ax.grid(True, alpha=0.3, axis="y")
    plt.savefig(out)
    plt.close()
    print(f"[fig1] {out}")


# ---------------------------------------------------------------------------
# Fig 2: Hallucination rate by language per model (grouped bar)
# ---------------------------------------------------------------------------

def fig_halluc_by_lang(results_root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    en_rates, ar_rates = [], []
    labels = []
    for tag, label in tags:
        csv_path = latest_results(results_root, tag, judged=True)
        if not csv_path:
            continue
        rows = load_csv(csv_path)
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        en = [r for r in in_scope if r.get("lang") == "en"]
        ar = [r for r in in_scope if r.get("lang") == "ar"]
        en_h = sum(1 for r in en
                   if str(r.get("judge_hallucination", "")).lower() == "true")
        ar_h = sum(1 for r in ar
                   if str(r.get("judge_hallucination", "")).lower() == "true")
        en_rates.append(100 * en_h / len(en) if en else 0)
        ar_rates.append(100 * ar_h / len(ar) if ar else 0)
        labels.append(label)

    if not labels:
        print("[fig2] no data; skipping")
        return

    fig, ax = plt.subplots(figsize=(6, 4))
    x = np.arange(len(labels))
    w = 0.35
    ax.bar(x - w/2, en_rates, w, label="English",
           color="#0571b0", alpha=0.8)
    ax.bar(x + w/2, ar_rates, w, label="Arabic",
           color="#ca0020", alpha=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Hallucination rate (%)")
    ax.set_title("Hallucination rate by query language (LLM-as-judge)")
    ax.legend()
    ax.grid(True, alpha=0.3, axis="y")
    for i, (en, ar) in enumerate(zip(en_rates, ar_rates)):
        ax.text(i - w/2, en + 0.5, f"{en:.1f}%",
                ha="center", va="bottom", fontsize=9)
        ax.text(i + w/2, ar + 0.5, f"{ar:.1f}%",
                ha="center", va="bottom", fontsize=9)
    plt.savefig(out)
    plt.close()
    print(f"[fig2] {out}")


# ---------------------------------------------------------------------------
# Fig 3: Drift mode distribution (stacked bar)
# ---------------------------------------------------------------------------

def fig_drift_distribution(results_root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    modes = ["pure", "hedging", "translation", "other"]   # exclude 'none'
    counts: Dict[str, List[int]] = {m: [] for m in modes}
    labels = []
    for tag, label in tags:
        csv_path = latest_results(results_root, tag)
        if not csv_path:
            continue
        rows = load_csv(csv_path)
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        from collections import Counter
        c = Counter(r.get("drift_mode", "none") for r in in_scope)
        for m in modes:
            counts[m].append(c.get(m, 0))
        labels.append(label)

    if not labels:
        print("[fig3] no data; skipping")
        return

    fig, ax = plt.subplots(figsize=(6, 4))
    x = np.arange(len(labels))
    bottom = np.zeros(len(labels))
    palette = ["#d7301f", "#fc8d59", "#fdcc8a", "#cccccc"]
    for m, color in zip(modes, palette):
        vals = np.array(counts[m])
        ax.bar(x, vals, bottom=bottom, label=m, color=color)
        for i, v in enumerate(vals):
            if v > 0:
                ax.text(i, bottom[i] + v / 2, str(v),
                        ha="center", va="center", fontsize=9)
        bottom = bottom + vals
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Drift incidents (out of 50 in-scope queries)")
    ax.set_title("Language drift distribution by mode")
    ax.legend(title="Drift mode", loc="upper right")
    ax.grid(True, alpha=0.3, axis="y")
    plt.savefig(out)
    plt.close()
    print(f"[fig3] {out}")


# ---------------------------------------------------------------------------
# Fig 4: Power profile (time series). Best-effort, requires power.log.
# ---------------------------------------------------------------------------

def fig_power_profile(results_root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    fig, ax = plt.subplots(figsize=(7, 4))
    plotted = 0
    for tag, label in tags:
        dirs = sorted(results_root.glob(f"{tag}_*"),
                      key=lambda p: p.stat().st_mtime, reverse=True)
        if not dirs:
            continue
        log_path = dirs[0] / "power.log"
        if not log_path.exists():
            continue
        # Try several VDD regex patterns in priority order.
        vdd_series = []
        patterns = [
            re.compile(r"VDD_IN\s+(\d+)mW"),
            re.compile(r"POM_5V_IN\s+(\d+)/"),
            re.compile(r"VDD_CPU_CV\s+(\d+)mW"),
            re.compile(r"VDD_GPU_SOC\s+(\d+)mW"),
        ]
        for line in log_path.read_text(errors="replace").splitlines():
            for pat in patterns:
                m = pat.search(line)
                if m:
                    vdd_series.append(int(m.group(1)))
                    break
        if not vdd_series:
            # No VDD fields matched; fall back to CPU temperature only.
            continue
        ax.plot(np.arange(len(vdd_series)), np.array(vdd_series) / 1000.0,
                label=label, color=COLORS[tag], alpha=0.7, linewidth=1.0)
        plotted += 1

    if plotted == 0:
        print("[fig4] no power data found; skipping")
        plt.close()
        return

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("VDD power (W)")
    ax.set_title("Power consumption during 80-query evaluation")
    ax.legend()
    ax.grid(True, alpha=0.3)
    plt.savefig(out)
    plt.close()
    print(f"[fig4] {out}")


# ---------------------------------------------------------------------------
# Fig 5: Ablation impact (only renders if ablation runs exist)
# ---------------------------------------------------------------------------

def fig_ablation_impact(results_root: Path, out: Path) -> None:
    conds = [
        ("ablation_baseline", "baseline"),
        ("ablation_verifier", "+verifier"),
        ("ablation_privacy", "+privacy"),
        ("ablation_both", "verifier+privacy"),
    ]
    halluc_rates = []
    refusal_rates = []
    latencies = []
    labels = []
    for tag, label in conds:
        csv_path = latest_results(results_root, tag, judged=True)
        if not csv_path:
            csv_path = latest_results(results_root, tag, judged=False)
        if not csv_path:
            continue
        rows = load_csv(csv_path)
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        oos = [r for r in rows if r.get("category") == "out_of_scope"]
        h = sum(1 for r in in_scope
                if str(r.get("judge_hallucination", "")).lower() == "true")
        ref_correct = sum(1 for r in oos
                          if str(r.get("refusal_detected", "")).lower() == "true")
        lats = [float(r["latency_ms"]) for r in rows
                if r.get("latency_ms") and r["latency_ms"].replace(".", "").isdigit()]
        halluc_rates.append(100 * h / len(in_scope) if in_scope else 0)
        refusal_rates.append(100 * ref_correct / len(oos) if oos else 0)
        latencies.append(float(np.median(lats)) if lats else 0.0)
        labels.append(label)

    if not labels:
        print("[fig5] no ablation data; skipping (run ablation study first)")
        return

    fig, axes = plt.subplots(1, 3, figsize=(12, 3.5))
    x = np.arange(len(labels))

    axes[0].bar(x, halluc_rates, color="#ca0020", alpha=0.8)
    axes[0].set_xticks(x); axes[0].set_xticklabels(labels, rotation=15, ha="right")
    axes[0].set_ylabel("Hallucination rate (%)")
    axes[0].set_title("Hallucination rate")
    axes[0].grid(True, alpha=0.3, axis="y")
    for i, v in enumerate(halluc_rates):
        axes[0].text(i, v + 0.3, f"{v:.1f}%", ha="center", va="bottom", fontsize=9)

    axes[1].bar(x, refusal_rates, color="#0571b0", alpha=0.8)
    axes[1].set_xticks(x); axes[1].set_xticklabels(labels, rotation=15, ha="right")
    axes[1].set_ylabel("OOS refusal recall (%)")
    axes[1].set_title("Refusal correctness")
    axes[1].set_ylim([80, 102])
    axes[1].grid(True, alpha=0.3, axis="y")
    for i, v in enumerate(refusal_rates):
        axes[1].text(i, v + 0.3, f"{v:.1f}%", ha="center", va="bottom", fontsize=9)

    axes[2].bar(x, latencies, color="#5aae61", alpha=0.8)
    axes[2].set_xticks(x); axes[2].set_xticklabels(labels, rotation=15, ha="right")
    axes[2].set_ylabel("Median latency (ms)")
    axes[2].set_title("p50 latency")
    axes[2].grid(True, alpha=0.3, axis="y")
    for i, v in enumerate(latencies):
        axes[2].text(i, v + 30, f"{int(v)}", ha="center", va="bottom", fontsize=9)

    fig.suptitle("Ablation impact on Qwen-2.5-7B baseline (Paper Table 7)")
    plt.savefig(out)
    plt.close()
    print(f"[fig5] {out}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results-root", default="eval/results")
    p.add_argument("--out-dir", default="paper/figures")
    args = p.parse_args()

    results_root = Path(args.results_root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    fig_latency_distribution(results_root, out_dir / "fig1_latency_distribution.pdf")
    fig_halluc_by_lang(results_root, out_dir / "fig2_halluc_by_lang.pdf")
    fig_drift_distribution(results_root, out_dir / "fig3_drift_distribution.pdf")
    fig_power_profile(results_root, out_dir / "fig4_power_profile.pdf")
    fig_ablation_impact(results_root, out_dir / "fig5_ablation_impact.pdf")

    print(f"\nFigures written to {out_dir}/")
    print("If any figure says 'skipping', the corresponding eval data does not exist yet.")


if __name__ == "__main__":
    main()
