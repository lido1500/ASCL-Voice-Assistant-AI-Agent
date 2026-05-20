"""Generate Fig 12 — Unified summary of all phases as a visual table.

This figure provides the single-page metrics overview recommended in
the audit (recommendation R5). Compresses Phase A (model selection),
Phase B+ (2D matrix), and Voice (cache regimes) into one comparative
view that reviewers can grasp at a glance.

Output: figures_v5/fig12_unified_summary.pdf
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import Rectangle, FancyBboxPatch
import numpy as np


OKABE = {
    "black": "#000000", "orange": "#E69F00", "skyblue": "#56B4E9",
    "green": "#009E73", "yellow": "#F0E442", "blue": "#0072B2",
    "vermilion": "#D55E00", "purple": "#CC79A7", "grey": "#999999",
}

mpl.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


def main():
    fig = plt.figure(figsize=(13, 8.5))
    gs = fig.add_gridspec(3, 1, hspace=0.55,
                          height_ratios=[1.0, 1.4, 1.0],
                          left=0.07, right=0.97, top=0.93, bottom=0.05)

    # =========================================================================
    # PHASE A — Model selection
    # =========================================================================
    ax_a = fig.add_subplot(gs[0])
    ax_a.set_xlim(0, 14)
    ax_a.set_ylim(0, 4)
    ax_a.axis("off")
    ax_a.text(7, 3.7, "Phase A — Primary LLM Selection (240 queries judged)",
              ha="center", va="center", fontsize=12, fontweight="bold",
              color=OKABE["blue"])

    headers = ["Backbone", "p50 (ms)", "Halluc EN", "Halluc AR",
               "Drift /50", "Lang. adh.", "Selection"]
    col_x = [0.5, 2.6, 4.5, 6.4, 8.3, 10.2, 12.0]
    rows = [
        ("Qwen-2.5-7B", "2590",  "12.0%", "0.0%",  "3",  "100%",
         "★ PRIMARY", OKABE["blue"]),
        ("Aya-Expanse-8B", "3546", "12.0%", "4.0%",  "5",  "94%",
         "Rejected (drift)", OKABE["vermilion"]),
        ("Qwen-2.5-3B",  "1655",  "16.0%", "4.0%",  "2",  "100%",
         "Verifier role", OKABE["green"]),
    ]
    # Header row
    for i, h in enumerate(headers):
        ax_a.text(col_x[i], 2.95, h, ha="left", va="center",
                  fontsize=9, fontweight="bold", color="#333")
    ax_a.plot([0.3, 13.7], [2.7, 2.7], color="#888", linewidth=0.8)

    for r_idx, row in enumerate(rows):
        y = 2.2 - r_idx * 0.55
        for i, val in enumerate(row[:-1]):
            color = row[-1] if i == 0 or i == 6 else "black"
            weight = "bold" if i == 6 or i == 0 else "normal"
            ax_a.text(col_x[i], y, val, ha="left", va="center",
                      fontsize=9, color=color, fontweight=weight)

    # =========================================================================
    # PHASE B+ — 2D matrix
    # =========================================================================
    ax_b = fig.add_subplot(gs[1])
    ax_b.set_xlim(0, 14)
    ax_b.set_ylim(0, 5.5)
    ax_b.axis("off")
    ax_b.text(7, 5.2,
              "Phase B+ — 2D Verifier Ablation (200 queries judged)",
              ha="center", va="center", fontsize=12, fontweight="bold",
              color=OKABE["blue"])
    ax_b.text(7, 4.75,
              "Headline: 36 percentage point reduction in over-rejection "
              "(strict v1 → 7B+τ=0.85)",
              ha="center", va="center", fontsize=10, style="italic",
              color=OKABE["vermilion"])

    headers_b = ["Configuration", "H %", "R %", "p50 ms",
                 "p95 ms", "Bad/50", "Decision paths", "Status"]
    col_xb = [0.4, 2.4, 3.6, 4.8, 6.4, 8.0, 9.7, 12.5]
    rows_b = [
        ("Phase A strict v1 (3B)", "2.0%", "40.0%", "4378", "7052", "21",
         "n/a (rule-based)", "PRIOR ART", OKABE["vermilion"]),
        ("v3 3B + τ=0.95", "4.0%", "22.0%", "3939", "7498", "13",
         "47 LLM + 4 override", "intermediate", "#888"),
        ("v3 3B + τ=0.85", "4.0%", "40.0%", "3998", "6940", "22",
         "47 LLM + 4 override", "DOMINATED", OKABE["grey"]),
        ("v3 7B + τ=0.95", "8.0%", "4.0%", "5139", "8984", "6",
         "51 LLM + 0 override", "good", OKABE["skyblue"]),
        ("v3 7B + τ=0.85 ★", "4.0%", "4.0%", "5178", "8820", "4",
         "51 LLM + 0 override", "DEPLOYED", OKABE["blue"]),
    ]
    for i, h in enumerate(headers_b):
        ax_b.text(col_xb[i], 4.15, h, ha="left", va="center",
                  fontsize=8.5, fontweight="bold", color="#333")
    ax_b.plot([0.3, 13.7], [3.95, 3.95], color="#888", linewidth=0.8)

    for r_idx, row in enumerate(rows_b):
        y = 3.50 - r_idx * 0.55
        config_color = row[-1]
        is_deployed = "DEPLOYED" in row[-2]
        is_prior = "PRIOR" in row[-2]
        if is_deployed or is_prior:
            rect = Rectangle((0.3, y - 0.2), 13.4, 0.42,
                             linewidth=0.0,
                             facecolor="#e6f3ff" if is_deployed else "#ffe6e6",
                             alpha=0.6, zorder=0)
            ax_b.add_patch(rect)
        for i, val in enumerate(row[:-1]):
            if i == 0:
                ax_b.text(col_xb[i], y, val, ha="left", va="center",
                          fontsize=9, fontweight="bold", color=config_color)
            elif i == 7:
                ax_b.text(col_xb[i], y, val, ha="left", va="center",
                          fontsize=9, fontweight="bold", color=config_color)
            else:
                ax_b.text(col_xb[i], y, val, ha="left", va="center",
                          fontsize=8.5, color="black")

    ax_b.text(7, 0.45,
              "Insight: 7B verifier achieves 100% llm_judged verdicts "
              "(zero override mechanisms required) — natural calibration.",
              ha="center", va="center", fontsize=9.5,
              style="italic", color=OKABE["green"])

    # =========================================================================
    # VOICE — Cache regimes
    # =========================================================================
    ax_v = fig.add_subplot(gs[2])
    ax_v.set_xlim(0, 14)
    ax_v.set_ylim(0, 4)
    ax_v.axis("off")
    ax_v.text(7, 3.7,
              "Voice Pipeline Deployment Validation (40 queries, "
              "100% reliability across both regimes)",
              ha="center", va="center", fontsize=12, fontweight="bold",
              color=OKABE["blue"])

    headers_v = ["Regime", "p50 ms", "p95 ms", "EN p50",
                 "AR p50", "Reliability", "Note"]
    col_xv = [0.4, 2.6, 4.0, 5.4, 6.8, 8.4, 10.6]
    rows_v = [
        ("Cold-cache (full pipeline)", "6915", "10228", "6046", "8272",
         "20/20", "Novel queries — verifier active", OKABE["skyblue"]),
        ("Warm-cache (FAQ hits)",     "11",   "76",    "11",   "10",
         "20/20", "Common queries — 628× speedup", OKABE["green"]),
    ]
    for i, h in enumerate(headers_v):
        ax_v.text(col_xv[i], 2.95, h, ha="left", va="center",
                  fontsize=9, fontweight="bold", color="#333")
    ax_v.plot([0.3, 13.7], [2.7, 2.7], color="#888", linewidth=0.8)

    for r_idx, row in enumerate(rows_v):
        y = 2.2 - r_idx * 0.65
        regime_color = row[-1]
        for i, val in enumerate(row[:-1]):
            if i == 0:
                ax_v.text(col_xv[i], y, val, ha="left", va="center",
                          fontsize=9.5, fontweight="bold", color=regime_color)
            else:
                ax_v.text(col_xv[i], y, val, ha="left", va="center",
                          fontsize=9, color="black")

    ax_v.text(7, 0.3,
              "Both regimes characterize real production behavior; "
              "Zipfian visitor query traffic exercises both paths.",
              ha="center", va="center", fontsize=9, style="italic",
              color="#444")

    # Save
    out = Path("figures_v5/fig12_unified_summary.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out)
    plt.close()
    print(f"[fig12] saved: {out}")


if __name__ == "__main__":
    main()
