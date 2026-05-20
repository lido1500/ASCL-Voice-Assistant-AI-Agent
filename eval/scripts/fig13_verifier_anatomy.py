"""Generate Fig 13 — Anatomy of a Verifier Verdict.

A two-panel figure that pairs the verifier's algorithmic structure
(left) with the actual decision-path frequencies observed in the 7B+t085
deployment cell and the 3B+t085 alternative (right). This concretizes
the regime-boundary claim — readers see WHICH paths fire in WHICH cell.

Output: figures_v5/fig13_verifier_anatomy.pdf
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon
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
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


def main():
    fig = plt.figure(figsize=(13, 8.5))
    gs = GridSpec(1, 2, figure=fig, width_ratios=[1.1, 1.0],
                  wspace=0.18,
                  left=0.04, right=0.97, top=0.94, bottom=0.05)

    # =========================================================================
    # LEFT — Verifier flow with PATHS labeled by deployment-cell frequencies
    # =========================================================================
    axL = fig.add_subplot(gs[0])
    axL.set_xlim(0, 10)
    axL.set_ylim(0, 12)
    axL.axis("off")
    axL.text(5, 11.6,
             "(A) Verifier algorithm with deployment-cell decision paths",
             ha="center", va="center", fontsize=11.5, fontweight="bold")
    axL.text(5, 11.15,
             "7B + τ=0.85 (deployed): 51 verdicts; "
             "3B + τ=0.85 (alternative): 51 verdicts",
             ha="center", va="center", fontsize=9, style="italic",
             color="#444")

    # Helper closures
    def diamond(cx, cy, w, h, label):
        pts = [(cx, cy + h/2), (cx + w/2, cy),
               (cx, cy - h/2), (cx - w/2, cy)]
        poly = Polygon(pts, closed=True,
                       linewidth=1.2, edgecolor="black",
                       facecolor="#FFE4CC")
        axL.add_patch(poly)
        axL.text(cx, cy, label, ha="center", va="center",
                 fontsize=8, fontweight="bold")

    def rect(cx, cy, w, h, label, color, sub=None):
        box = FancyBboxPatch(
            (cx - w/2, cy - h/2), w, h,
            boxstyle="round,pad=0.02,rounding_size=0.04",
            linewidth=1.3, edgecolor="black", facecolor=color)
        axL.add_patch(box)
        if sub:
            axL.text(cx, cy + h*0.18, label,
                     ha="center", va="center",
                     fontsize=8.5, fontweight="bold")
            axL.text(cx, cy - h*0.22, sub,
                     ha="center", va="center",
                     fontsize=7, color="#444")
        else:
            axL.text(cx, cy, label,
                     ha="center", va="center",
                     fontsize=8.5, fontweight="bold")

    def arrow(x1, y1, x2, y2, label=None, color="black", offset=(0,0)):
        a = FancyArrowPatch((x1, y1), (x2, y2),
                            arrowstyle="->", mutation_scale=10,
                            linewidth=1.0, color=color)
        axL.add_patch(a)
        if label:
            mx, my = (x1+x2)/2 + offset[0], (y1+y2)/2 + offset[1]
            axL.text(mx, my, label, ha="center", va="center",
                     fontsize=7,
                     bbox=dict(facecolor="white", edgecolor="none",
                               alpha=0.85, pad=1))

    # Entry
    rect(5, 10.5, 3.0, 0.55, "Verifier entry", "#F0F0F0")
    arrow(5, 10.2, 5, 9.95)

    # Diamond 1: refusal pattern
    diamond(5, 9.3, 4.4, 0.95,
            "Refusal pattern match?")
    # YES path
    arrow(7.2, 9.3, 8.4, 9.3, label="yes")
    rect(9.0, 9.3, 1.1, 0.55, "TRUE", "#D5F4E6")
    axL.text(9.0, 8.95, "shortcircuit",
             ha="center", va="center", fontsize=6.5,
             style="italic", color="#444")
    axL.text(9.65, 9.3, "[7B: 0]\n[3B: 0]",
             ha="left", va="center", fontsize=7, color=OKABE["grey"])

    arrow(5, 8.85, 5, 8.55, label="no")

    # LLM call
    rect(5, 8.15, 3.6, 0.7, "Call verifier LLM",
         "#F0E5FA",
         sub="→ {entailed, conf, reason}")
    arrow(5, 7.8, 5, 7.5)

    # Diamond 2: entailed?
    diamond(5, 6.9, 2.4, 0.85, "entailed = True?")
    # YES path
    arrow(6.2, 6.9, 8.4, 6.9, label="yes")
    rect(9.0, 6.9, 1.1, 0.55, "TRUE", "#D5F4E6")
    axL.text(9.0, 6.55, "llm_judged",
             ha="center", va="center", fontsize=6.5,
             style="italic", color="#444")
    axL.text(9.65, 6.9, "[7B: 51]\n[3B: 47]",
             ha="left", va="center", fontsize=7,
             fontweight="bold", color=OKABE["green"])

    arrow(5, 6.45, 5, 6.15, label="no")

    # Diamond 3: incompleteness?
    diamond(5, 5.55, 4.2, 0.85,
            "Reason matches\nincompleteness pattern?")
    # YES path
    arrow(7.1, 5.55, 8.4, 5.55, label="yes")
    rect(9.0, 5.55, 1.1, 0.55, "TRUE", "#FAE6E6")
    axL.text(9.0, 5.20, "incomplete",
             ha="center", va="center", fontsize=6.5,
             style="italic", color=OKABE["vermilion"])
    axL.text(9.65, 5.55, "[7B: 0]\n[3B: 1]",
             ha="left", va="center", fontsize=7,
             fontweight="bold", color=OKABE["vermilion"])

    arrow(5, 5.10, 5, 4.80, label="no")

    # Diamond 4: empty/vague reason?
    diamond(5, 4.20, 3.4, 0.85, "Reason empty / vague?")
    # YES path
    arrow(6.7, 4.2, 8.4, 4.2, label="yes")
    rect(9.0, 4.2, 1.1, 0.55, "TRUE", "#FAE6E6")
    axL.text(9.0, 3.85, "vague",
             ha="center", va="center", fontsize=6.5,
             style="italic", color=OKABE["vermilion"])
    axL.text(9.65, 4.2, "[7B: 0]\n[3B: 0]",
             ha="left", va="center", fontsize=7,
             color=OKABE["grey"])

    arrow(5, 3.75, 5, 3.45, label="no")

    # Diamond 5: conf < tau
    diamond(5, 2.85, 2.4, 0.85, "conf < τ ?")
    # YES path
    arrow(6.2, 2.85, 8.4, 2.85, label="yes")
    rect(9.0, 2.85, 1.1, 0.55, "TRUE", "#FAE6E6")
    axL.text(9.0, 2.50, "below_thresh",
             ha="center", va="center", fontsize=6.5,
             style="italic", color=OKABE["vermilion"])
    axL.text(9.65, 2.85, "[7B: 0]\n[3B: 3]",
             ha="left", va="center", fontsize=7,
             fontweight="bold", color=OKABE["vermilion"])

    arrow(5, 2.40, 5, 2.10, label="no")

    # Final FALSE
    rect(5, 1.65, 2.0, 0.55, "FALSE", "#FCE0E0")
    axL.text(5, 1.30, "llm_judged (refusal)",
             ha="center", va="center", fontsize=6.5,
             style="italic", color="#444")

    # Footer note
    axL.text(5, 0.6,
             "Pattern: 7B verifier hits ONLY the green path (llm_judged TRUE).\n"
             "3B requires the red overrides for 4 out of 51 verdicts (7.8%).",
             ha="center", va="center", fontsize=8.5,
             style="italic",
             bbox=dict(boxstyle="round,pad=0.4",
                       facecolor="#fafafa", edgecolor="#ccc"))

    # =========================================================================
    # RIGHT — Comparison bars: cumulative path activations per cell
    # =========================================================================
    axR = fig.add_subplot(gs[1])
    axR.set_title("(B) Override-mechanism activation rate by cell",
                  fontsize=11.5, fontweight="bold", pad=12)

    cells = ["3B + τ=0.95", "3B + τ=0.85", "7B + τ=0.95", "7B + τ=0.85\n★ DEPLOYED"]
    llm_judged = [47, 47, 51, 51]
    incomplete_override = [0, 1, 0, 0]   # incompleteness override
    threshold_override = [4, 3, 0, 0]     # below-threshold override
    # Note: from prior data: 3B+t095 had 47+4=51, no incompleteness firing visible

    x = np.arange(len(cells))
    w = 0.6

    # Stacked bars
    bars1 = axR.bar(x, llm_judged, w,
                    label="llm_judged\n(natural calibration)",
                    color=OKABE["green"], edgecolor="black", linewidth=0.7,
                    alpha=0.85)
    bars2 = axR.bar(x, incomplete_override, w, bottom=llm_judged,
                    label="incomplete override\n(reason-pattern)",
                    color=OKABE["yellow"], edgecolor="black", linewidth=0.7,
                    alpha=0.95)
    bottoms3 = [a+b for a,b in zip(llm_judged, incomplete_override)]
    bars3 = axR.bar(x, threshold_override, w, bottom=bottoms3,
                    label="below_threshold override\n(conf < τ)",
                    color=OKABE["vermilion"], edgecolor="black", linewidth=0.7,
                    alpha=0.95)

    for i, (lj, ic, th) in enumerate(zip(llm_judged, incomplete_override, threshold_override)):
        total = lj + ic + th
        # Annotate each segment if non-trivial
        if lj > 0:
            axR.text(i, lj/2, f"{lj}", ha="center", va="center",
                     fontsize=11, fontweight="bold", color="white")
        if ic > 0:
            axR.text(i, lj + ic/2, f"{ic}", ha="center", va="center",
                     fontsize=9, fontweight="bold")
        if th > 0:
            axR.text(i, lj + ic + th/2, f"{th}", ha="center", va="center",
                     fontsize=9, fontweight="bold", color="white")
        # Total above bar
        natural_pct = 100 * lj / total
        axR.text(i, total + 1.6, f"{natural_pct:.0f}% natural",
                 ha="center", va="bottom", fontsize=8.5,
                 fontweight="bold",
                 color=OKABE["green"] if natural_pct == 100 else "#444")

    # Highlight deployed cell
    axR.add_patch(FancyBboxPatch(
        (3 - w/2 - 0.05, -0.5), w + 0.1, 56,
        boxstyle="round,pad=0.02,rounding_size=0.05",
        linewidth=2.4, edgecolor=OKABE["blue"],
        facecolor="none", zorder=10))

    axR.set_xticks(x)
    axR.set_xticklabels(cells, fontsize=8.5)
    axR.set_ylabel("Verifier verdicts (out of 51 in-scope)",
                   fontsize=10, fontweight="bold")
    axR.set_ylim(0, 60)
    axR.grid(axis="y", alpha=0.4)
    axR.spines["top"].set_visible(False)
    axR.spines["right"].set_visible(False)
    axR.legend(loc="upper right", fontsize=8.5, frameon=True,
               bbox_to_anchor=(1.0, 0.85))

    # Annotation: regime boundary
    axR.annotate("Regime boundary",
                 xy=(2.0, 50), xytext=(0.5, 56),
                 fontsize=11, fontweight="bold",
                 color=OKABE["blue"],
                 arrowprops=dict(arrowstyle="->", color=OKABE["blue"],
                                 linewidth=1.8))
    axR.text(0.5, 53, "verifier capacity threshold",
             fontsize=8, style="italic", color=OKABE["blue"])

    # Save
    out = Path("figures_v5/fig13_verifier_anatomy.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out)
    plt.close()
    print(f"[fig13] saved: {out}")


if __name__ == "__main__":
    main()
