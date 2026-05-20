"""Generate Fig 0b — Verifier decision-flow diagram for paper §3.2.

Visual flowchart equivalent of Algorithm 1. Helps reviewers grasp the
override structure quickly without parsing pseudocode.

Output: figures_v5/fig0b_verifier_flow.pdf
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon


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


def diamond(ax, cx, cy, w, h, label, color="#FFF7E6"):
    """Decision diamond."""
    pts = [(cx, cy + h/2), (cx + w/2, cy),
           (cx, cy - h/2), (cx - w/2, cy)]
    poly = Polygon(pts, closed=True,
                   linewidth=1.4, edgecolor="black",
                   facecolor=color)
    ax.add_patch(poly)
    ax.text(cx, cy, label, ha="center", va="center",
            fontsize=8.5, fontweight="bold")


def rect(ax, cx, cy, w, h, label, color="#E0F4F8", sub=None, special=False):
    box = FancyBboxPatch(
        (cx - w/2, cy - h/2), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.04",
        linewidth=2.0 if special else 1.2,
        edgecolor=OKABE["vermilion"] if special else "black",
        facecolor=color,
    )
    ax.add_patch(box)
    if sub:
        ax.text(cx, cy + h*0.18, label,
                ha="center", va="center",
                fontsize=9, fontweight="bold")
        ax.text(cx, cy - h*0.22, sub,
                ha="center", va="center",
                fontsize=7, style="italic", color="#444")
    else:
        ax.text(cx, cy, label,
                ha="center", va="center",
                fontsize=9, fontweight="bold")


def arrow(ax, x1, y1, x2, y2, label=None, color="black", offset=(0, 0)):
    a = FancyArrowPatch(
        (x1, y1), (x2, y2),
        arrowstyle="->", mutation_scale=12,
        linewidth=1.3, color=color,
    )
    ax.add_patch(a)
    if label:
        mx, my = (x1 + x2)/2 + offset[0], (y1 + y2)/2 + offset[1]
        ax.text(mx, my, label, ha="center", va="center",
                fontsize=7.5,
                bbox=dict(facecolor="white", edgecolor="none",
                          alpha=0.9, pad=1))


def main():
    fig, ax = plt.subplots(figsize=(8.5, 11))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 14)
    ax.set_aspect("equal")
    ax.axis("off")

    # Title
    ax.text(5, 13.5,
            "Calibrated Grounding Verifier — Decision Flow",
            ha="center", va="center", fontsize=12, fontweight="bold")
    ax.text(5, 13.05,
            "Inputs: query q, retrieved context C, candidate answer a, threshold τ",
            ha="center", va="center", fontsize=8.5, style="italic",
            color="#444")

    # Start node
    rect(ax, 5, 12.2, 3.4, 0.65, "Verifier entry", "#F0F0F0",
         sub="(invoked after primary LLM completes)")

    arrow(ax, 5, 11.85, 5, 11.5)

    # Diamond 1: refusal pattern?
    diamond(ax, 5, 10.9, 4.8, 1.2,
            "Does answer match refusal pattern?\n(12 EN + 6 AR regex)",
            color="#FFE4CC")

    # YES (right): refusal_shortcircuit
    arrow(ax, 7.4, 10.9, 8.3, 10.9, label="yes")
    rect(ax, 9, 10.9, 1.2, 0.7, "TRUE", "#D5F4E6",
         sub="refusal_short-\ncircuit", special=True)

    # NO (down): continue
    arrow(ax, 5, 10.3, 5, 9.85, label="no")

    # Box: call verifier LLM
    rect(ax, 5, 9.3, 4.4, 1.0, "Call verifier LLM",
         "#F0E5FA",
         sub="(same Qwen-7B in VRAM, distinct prompt)\n"
             "→ {entailed: bool, conf: float, reason: str}")

    arrow(ax, 5, 8.8, 5, 8.45)

    # Diamond 2: entailed?
    diamond(ax, 5, 7.85, 3.0, 1.0, "entailed = True ?",
            color="#E0F4F8")

    # YES (right): llm_judged TRUE
    arrow(ax, 6.5, 7.85, 8.3, 7.85, label="yes")
    rect(ax, 9, 7.85, 1.2, 0.7, "TRUE", "#D5F4E6",
         sub="llm_judged")

    # NO (down)
    arrow(ax, 5, 7.35, 5, 6.95, label="no")

    # Diamond 3: incompleteness pattern
    diamond(ax, 5, 6.4, 4.8, 1.0,
            "reason matches incompleteness?\n(5 EN + 3 AR patterns)",
            color="#FFE4CC")

    # YES (right): override
    arrow(ax, 7.4, 6.4, 8.3, 6.4, label="yes")
    rect(ax, 9, 6.4, 1.2, 0.7, "TRUE", "#FAE6E6",
         sub="rejection_\noverridden_\nincomplete", special=True)

    # NO (down)
    arrow(ax, 5, 5.9, 5, 5.5, label="no")

    # Diamond 4: empty / vague reason
    diamond(ax, 5, 4.95, 3.8, 1.0,
            "reason empty / vague?",
            color="#FFE4CC")

    # YES (right): override
    arrow(ax, 6.9, 4.95, 8.3, 4.95, label="yes")
    rect(ax, 9, 4.95, 1.2, 0.7, "TRUE", "#FAE6E6",
         sub="rejection_\noverridden_\nvague", special=True)

    # NO (down)
    arrow(ax, 5, 4.45, 5, 4.05, label="no")

    # Diamond 5: confidence < tau
    diamond(ax, 5, 3.5, 3.4, 1.0,
            "conf < τ ?",
            color="#FFE4CC")

    # YES (right): override
    arrow(ax, 6.7, 3.5, 8.3, 3.5, label="yes")
    rect(ax, 9, 3.5, 1.2, 0.7, "TRUE", "#FAE6E6",
         sub="rejection_\nbelow_\nthreshold", special=True)

    # NO (down): final FALSE
    arrow(ax, 5, 3.0, 5, 2.6, label="no")
    rect(ax, 5, 2.2, 2.5, 0.7, "FALSE", "#FCE0E0",
         sub="llm_judged\n(refusal emitted)", special=True)

    # Bottom legend / box
    ax.text(5, 1.3,
            "ALL paths log a decision_path identifier for post-hoc auditing.\n"
            "Override conditions execute IN ORDER.\n"
            "On verifier-LLM exception or parse failure, the verdict fails open (TRUE).",
            ha="center", va="top", fontsize=8, style="italic",
            color="#333", linespacing=1.4,
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#fafafa",
                      edgecolor="#ccc"))

    # Side legend
    ax.text(0.3, 12.4, "Legend:", fontsize=9, fontweight="bold")
    legend_items = [
        ("Decision diamond", "#FFE4CC"),
        ("Process node", "#F0E5FA"),
        ("TRUE outcome", "#D5F4E6"),
        ("Override path (red border)", "#FAE6E6"),
        ("FALSE outcome", "#FCE0E0"),
    ]
    for i, (lbl, color) in enumerate(legend_items):
        from matplotlib.patches import Rectangle
        r = Rectangle((0.3, 11.9 - i*0.32), 0.4, 0.22,
                      linewidth=0.8, edgecolor="black", facecolor=color)
        ax.add_patch(r)
        ax.text(0.85, 12.0 - i*0.32, lbl, fontsize=7.5, va="center")

    out = Path("figures_v5/fig0b_verifier_flow.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out)
    plt.close()
    print(f"[fig0b] saved: {out}")


if __name__ == "__main__":
    main()
