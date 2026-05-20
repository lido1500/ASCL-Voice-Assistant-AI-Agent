"""Generate Fig 11 — Headline summary infographic.

This is the paper's most memorable single image. It tells the full story
in one figure: the problem (over-rejection), the solution (calibrated
2D ablation), the result (90% over-rejection reduction), and the
deployment validation (cache regimes).

Designed to be the figure reviewers remember.

Output: figures_v5/fig11_headline_summary.pdf
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
from matplotlib.gridspec import GridSpec
import numpy as np


OKABE = {
    "black": "#000000", "orange": "#E69F00", "skyblue": "#56B4E9",
    "green": "#009E73", "yellow": "#F0E442", "blue": "#0072B2",
    "vermilion": "#D55E00", "purple": "#CC79A7", "grey": "#999999",
}

mpl.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "axes.spines.top": False, "axes.spines.right": False,
    "savefig.dpi": 300, "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


def main():
    fig = plt.figure(figsize=(13.5, 9.5))
    gs = GridSpec(3, 4, figure=fig,
                  hspace=0.7, wspace=0.45,
                  height_ratios=[0.4, 1.0, 1.0],
                  left=0.06, right=0.97, top=0.95, bottom=0.05)

    # ---- Top banner: project headline ----
    banner = fig.add_subplot(gs[0, :])
    banner.axis("off")
    banner.text(0.5, 0.85,
                "ASCL AI Assistance Tool — Bilingual Edge-Deployed RAG",
                ha="center", va="center", fontsize=15, fontweight="bold")
    banner.text(0.5, 0.45,
                "NVIDIA Jetson AGX Orin 64GB · Modern Standard Arabic + English · "
                "Patent SAIP SA 19434 · RDIA-funded · Prince Sultan University",
                ha="center", va="center", fontsize=10, style="italic",
                color="#444")
    banner.text(0.5, 0.08,
                "Headline: 36 percentage point reduction in over-rejection "
                "(90% relative) while preserving hallucination resistance",
                ha="center", va="center", fontsize=11.5, fontweight="bold",
                color=OKABE["vermilion"])

    # ---- Panel A (top-left): Pareto frontier (the safety/utility headline)
    ax1 = fig.add_subplot(gs[1, 0:2])
    points = [
        ("Baseline\n(no verifier)", 0.0, 4.0, OKABE["grey"], "o", (5, 18)),
        ("Strict-prompt\nprior art", 40.0, 2.0, OKABE["vermilion"], "s", (-5, -28)),
        ("3B + tau=0.95", 22.0, 4.0, OKABE["orange"], "D", (8, 8)),
        ("3B + tau=0.85", 40.0, 4.0, OKABE["yellow"], "v", (8, 8)),
        ("7B + tau=0.95", 4.0, 8.0, OKABE["skyblue"], "^", (8, 4)),
        ("7B + tau=0.85\nDEPLOYED", 4.0, 4.0, OKABE["blue"], "P", (12, -22)),
    ]
    for name, r, h, color, marker, txt_offset in points:
        is_deployed = "DEPLOYED" in name
        is_pareto = name in ("Baseline\n(no verifier)",
                              "Strict-prompt\nprior art",
                              "7B + tau=0.85\nDEPLOYED")
        ax1.scatter([r], [h], s=380 if is_deployed else 250,
                    marker=marker, color=color,
                    edgecolor="black", linewidth=2.4 if is_deployed else 1.2,
                    zorder=3,
                    label=name + (" (Pareto)" if is_pareto else ""))
        ax1.annotate(name.replace("\n", " "),
                     (r, h),
                     xytext=txt_offset,
                     textcoords="offset points",
                     fontsize=8,
                     ha="left" if txt_offset[0] >= 0 else "right",
                     fontweight="bold" if is_deployed else "normal",
                     color=OKABE["vermilion"] if is_deployed else "#333")

    # Pareto frontier line
    pareto = sorted([
        (40.0, 2.0), (4.0, 4.0), (0.0, 4.0)
    ], key=lambda p: p[0])
    xs, ys = [p[0] for p in pareto], [p[1] for p in pareto]
    ax1.plot(xs, ys, "--", color=OKABE["green"], linewidth=2.0,
             alpha=0.6, zorder=1, label="Pareto frontier")

    # Arrow showing the improvement direction
    ax1.annotate("", xy=(4, 4), xytext=(40, 2),
                 arrowprops=dict(arrowstyle="->",
                                 color=OKABE["green"],
                                 linewidth=3, alpha=0.4,
                                 connectionstyle="arc3,rad=-0.25"))
    ax1.text(20, 0.9,
             "−36 pp\n(90% relative\nreduction)",
             ha="center", va="center",
             fontsize=10, fontweight="bold",
             color=OKABE["green"],
             bbox=dict(boxstyle="round,pad=0.4",
                       facecolor="white", edgecolor=OKABE["green"],
                       linewidth=1.4))

    ax1.set_xlabel("Over-rejection rate (%)", fontsize=10, fontweight="bold")
    ax1.set_ylabel("Confident hallucination rate (%)",
                   fontsize=10, fontweight="bold")
    ax1.set_title("(A) Pareto frontier: safety vs. utility",
                  fontsize=11, fontweight="bold")
    ax1.set_xlim(-3, 47)
    ax1.set_ylim(-1, 10)
    ax1.grid(True, alpha=0.4)
    ax1.legend(loc="upper right", fontsize=7.5, frameon=True)

    # ---- Panel B (top-right): 2D ablation matrix ----
    ax2 = fig.add_subplot(gs[1, 2:4])
    matrix = np.array([
        [22, 40],   # 3B row: t=0.95, t=0.85
        [4, 4],     # 7B row
    ])
    im = ax2.imshow(matrix, cmap="Blues", aspect="auto", vmin=0, vmax=45)
    for i in range(2):
        for j in range(2):
            v = matrix[i, j]
            color = "white" if v > 25 else "black"
            ax2.text(j, i, f"{v}%", ha="center", va="center",
                     fontsize=20, fontweight="bold", color=color)
            ax2.text(j, i + 0.30, "over-rej",
                     ha="center", va="center",
                     fontsize=8, color=color, style="italic")

    # Highlight the deployed cell
    rect = Rectangle((-0.5, 0.5), 2.0, 1.0,
                     linewidth=4.0, edgecolor=OKABE["vermilion"],
                     facecolor="none", zorder=10)
    ax2.add_patch(rect)
    ax2.text(0, 1.85, "Bottom row (7B verifier): UNIFORMLY SAFE",
             ha="center", va="center",
             fontsize=10, color=OKABE["vermilion"], fontweight="bold")

    ax2.set_xticks([0, 1])
    ax2.set_xticklabels(["tau = 0.95", "tau = 0.85"], fontsize=10)
    ax2.set_yticks([0, 1])
    ax2.set_yticklabels(["3B verifier", "7B verifier"], fontsize=10)
    ax2.set_title("(B) 2D ablation: model size dominates threshold",
                  fontsize=11, fontweight="bold")
    plt.colorbar(im, ax=ax2, label="Over-rejection (%)", shrink=0.6)

    # ---- Panel C (bottom-left): regime-boundary insight (decision paths) ----
    ax3 = fig.add_subplot(gs[2, 0])
    cells = ["3B\ntau=0.85", "7B\ntau=0.95", "7B\ntau=0.85"]
    llm_judged = [47, 51, 51]
    overrides = [4, 0, 0]
    x = np.arange(len(cells))
    w = 0.5

    bars1 = ax3.bar(x, llm_judged, w, label="llm_judged\n(natural)",
                    color=OKABE["green"], edgecolor="black", linewidth=0.8,
                    alpha=0.85)
    bars2 = ax3.bar(x, overrides, w, bottom=llm_judged,
                    label="override\nrequired",
                    color=OKABE["vermilion"], edgecolor="black", linewidth=0.8,
                    alpha=0.85)
    for i, (lj, ov) in enumerate(zip(llm_judged, overrides)):
        pct = 100 * lj / (lj + ov)
        ax3.text(i, lj + ov + 1, f"{pct:.0f}%",
                 ha="center", va="bottom", fontsize=10, fontweight="bold")
    ax3.set_xticks(x)
    ax3.set_xticklabels(cells, fontsize=8)
    ax3.set_ylabel("Verifier verdicts (51 total)", fontsize=9)
    ax3.set_title("(C) Regime boundary:\n7B needs zero overrides",
                  fontsize=10, fontweight="bold")
    ax3.legend(loc="lower right", fontsize=7)
    ax3.set_ylim(0, 60)

    # ---- Panel D (bottom-mid-left): cache regime contrast ----
    ax4 = fig.add_subplot(gs[2, 1])
    regimes = ["Cold-cache\n(novel)", "Warm-cache\n(common)"]
    p50_vals = [6915, 11]
    colors = [OKABE["skyblue"], OKABE["green"]]
    bars = ax4.bar(regimes, p50_vals, color=colors,
                   edgecolor="black", linewidth=1.0, alpha=0.85)
    ax4.set_yscale("log")
    for bar, v in zip(bars, p50_vals):
        ax4.text(bar.get_x() + bar.get_width()/2,
                 bar.get_height() * 1.5,
                 f"{v} ms", ha="center", va="bottom",
                 fontsize=11, fontweight="bold")
    ax4.text(0.5, 0.95, "628x speedup",
             transform=ax4.transAxes, ha="center", va="top",
             fontsize=10, fontweight="bold", color=OKABE["vermilion"],
             bbox=dict(boxstyle="round,pad=0.3", facecolor="white",
                       edgecolor=OKABE["vermilion"]))
    ax4.set_ylabel("Voice p50 latency (ms)", fontsize=9)
    ax4.set_title("(D) Voice deployment:\ncache regimes",
                  fontsize=10, fontweight="bold")
    ax4.set_ylim(5, 30000)

    # ---- Panel E (bottom-mid-right): language asymmetry ----
    ax5 = fig.add_subplot(gs[2, 2])
    models = ["Qwen-7B", "Aya-8B", "Qwen-3B"]
    en_h = [12.0, 12.0, 16.0]
    ar_h = [0.0, 4.0, 4.0]
    x = np.arange(len(models))
    w = 0.36
    b1 = ax5.bar(x - w/2, en_h, w, label="English",
                 color=OKABE["blue"], edgecolor="black", linewidth=0.8,
                 alpha=0.85)
    b2 = ax5.bar(x + w/2, ar_h, w, label="Arabic",
                 color=OKABE["vermilion"], edgecolor="black", linewidth=0.8,
                 alpha=0.85)
    for bars in [b1, b2]:
        for bar in bars:
            ax5.text(bar.get_x() + bar.get_width()/2,
                     bar.get_height() + 0.4,
                     f"{bar.get_height():.0f}%",
                     ha="center", va="bottom", fontsize=8)
    ax5.set_xticks(x)
    ax5.set_xticklabels(models, fontsize=8.5, rotation=10, ha="right")
    ax5.set_ylabel("Hallucination rate (%)", fontsize=9)
    ax5.set_title("(E) Counter-intuitive:\nEN halluc > AR halluc",
                  fontsize=10, fontweight="bold")
    ax5.legend(fontsize=8, loc="upper right")
    ax5.set_ylim(0, 22)

    # ---- Panel F (bottom-right): total bad outcomes reduction ----
    ax6 = fig.add_subplot(gs[2, 3])
    conds = ["Strict\nv1", "3B+t095", "3B+t085", "7B+t095", "7B+t085\nDEPLOYED"]
    bad = [21, 13, 22, 6, 4]
    colors = [OKABE["vermilion"], OKABE["orange"], OKABE["yellow"],
              OKABE["skyblue"], OKABE["blue"]]
    bars = ax6.bar(conds, bad, color=colors,
                   edgecolor="black", linewidth=0.8, alpha=0.85)
    bars[-1].set_edgecolor(OKABE["vermilion"])
    bars[-1].set_linewidth(2.5)
    for bar, v in zip(bars, bad):
        ax6.text(bar.get_x() + bar.get_width()/2,
                 bar.get_height() + 0.4,
                 f"{v}", ha="center", va="bottom",
                 fontsize=10, fontweight="bold")
    ax6.set_ylabel("Total bad outcomes / 50", fontsize=9)
    ax6.set_title("(F) User-visible failures:\n5.25x reduction",
                  fontsize=10, fontweight="bold")
    ax6.set_xticks(range(len(conds)))
    ax6.set_xticklabels(conds, fontsize=7.5, rotation=20, ha="right")
    ax6.set_ylim(0, 28)

    # Save
    out = Path("figures_v5/fig11_headline_summary.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out)
    plt.close()
    print(f"[fig11] saved: {out}")


if __name__ == "__main__":
    main()
