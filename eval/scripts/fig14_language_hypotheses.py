"""Generate Fig 14 — Language Asymmetry: Hypothesis Space.

Visualizes the H1/H2/H3 hypotheses for the counter-intuitive English-favoring
hallucination asymmetry, paired with the empirical evidence and a roadmap of
what controlled experiments would distinguish them.

This is a discussion-section figure that frames the language-asymmetry
finding as a research question requiring future work, while making the
existing evidence visually compelling.

Output: figures_v5/fig14_language_hypotheses.pdf
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyBboxPatch, Rectangle, FancyArrowPatch
from matplotlib.gridspec import GridSpec
import numpy as np


OKABE = {
    "black": "#000000", "orange": "#E69F00", "skyblue": "#56B4E9",
    "green": "#009E73", "yellow": "#F0E442", "blue": "#0072B2",
    "vermilion": "#D55E00", "purple": "#CC79A7", "grey": "#999999",
}

mpl.rcParams.update({
    "font.family": "serif", "font.size": 9,
    "savefig.dpi": 300, "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


def main():
    fig = plt.figure(figsize=(13, 8.5))
    gs = GridSpec(2, 3, figure=fig,
                  hspace=0.5, wspace=0.4,
                  height_ratios=[1.0, 1.1],
                  left=0.06, right=0.97, top=0.92, bottom=0.06)

    fig.suptitle(
        "Language Asymmetry: Three Hypotheses for the English > Arabic "
        "Hallucination Gap",
        fontsize=13, fontweight="bold", y=0.97)

    # =========================================================================
    # TOP-LEFT: The empirical evidence (the gap, made visceral)
    # =========================================================================
    ax_evid = fig.add_subplot(gs[0, 0])
    models = ["Qwen-7B", "Aya-8B", "Qwen-3B"]
    en_h = [12.0, 12.0, 16.0]
    ar_h = [0.0, 4.0, 4.0]
    gap = [e - a for e, a in zip(en_h, ar_h)]

    x = np.arange(len(models))
    w = 0.36
    b1 = ax_evid.bar(x - w/2, en_h, w, label="English",
                     color=OKABE["blue"], edgecolor="black",
                     linewidth=0.8, alpha=0.85)
    b2 = ax_evid.bar(x + w/2, ar_h, w, label="Arabic",
                     color=OKABE["vermilion"], edgecolor="black",
                     linewidth=0.8, alpha=0.85)
    for bars in [b1, b2]:
        for bar in bars:
            ax_evid.text(bar.get_x() + bar.get_width()/2,
                         bar.get_height() + 0.4,
                         f"{bar.get_height():.0f}%",
                         ha="center", va="bottom", fontsize=8.5,
                         fontweight="bold")

    # Gap annotation between bar pairs
    for i, g in enumerate(gap):
        y_top = max(en_h[i], ar_h[i]) + 2.5
        ax_evid.annotate("", xy=(i - w/2, y_top), xytext=(i + w/2, y_top),
                         arrowprops=dict(arrowstyle="<->",
                                         color=OKABE["green"],
                                         linewidth=1.5))
        ax_evid.text(i, y_top + 0.5, f"+{g:.0f}pp",
                     ha="center", va="bottom", fontsize=8.5,
                     color=OKABE["green"], fontweight="bold")

    ax_evid.set_xticks(x)
    ax_evid.set_xticklabels(models, fontsize=8.5)
    ax_evid.set_ylabel("Confident hallucination (%)", fontsize=9.5)
    ax_evid.set_title("(A) Evidence: All 3 backbones show EN > AR",
                      fontsize=10, fontweight="bold")
    ax_evid.legend(fontsize=8.5, loc="upper left")
    ax_evid.set_ylim(0, 24)
    ax_evid.spines["top"].set_visible(False)
    ax_evid.spines["right"].set_visible(False)
    ax_evid.grid(axis="y", alpha=0.3)

    # =========================================================================
    # TOP-MIDDLE: H1 — Training-data dominance
    # =========================================================================
    ax_h1 = fig.add_subplot(gs[0, 1])
    ax_h1.set_xlim(0, 10)
    ax_h1.set_ylim(0, 10)
    ax_h1.axis("off")

    ax_h1.text(5, 9.4, "(B) H1: Training-data dominance",
               ha="center", va="center", fontsize=10, fontweight="bold",
               color=OKABE["blue"])
    # Pie-style visualization of training data
    en_share = 80
    ar_share = 5
    other = 15
    ax_h1.text(5, 8.2, "Pre-training data (illustrative)",
               ha="center", va="center", fontsize=8, style="italic",
               color="#444")

    # Stacked horizontal bar showing training data share
    bar_y = 6.8
    bar_w_total = 7
    bar_h = 0.7
    bar_x = 1.5
    # English bar
    ax_h1.add_patch(Rectangle((bar_x, bar_y),
                               bar_w_total * en_share/100, bar_h,
                               facecolor=OKABE["blue"],
                               edgecolor="black", linewidth=0.8))
    ax_h1.text(bar_x + bar_w_total*en_share/200, bar_y + bar_h/2,
               f"English ~{en_share}%", ha="center", va="center",
               fontsize=8, color="white", fontweight="bold")
    # Other languages
    other_x = bar_x + bar_w_total * en_share/100
    ax_h1.add_patch(Rectangle((other_x, bar_y),
                               bar_w_total * other/100, bar_h,
                               facecolor=OKABE["grey"],
                               edgecolor="black", linewidth=0.8))
    # Arabic
    ar_x = other_x + bar_w_total * other/100
    ax_h1.add_patch(Rectangle((ar_x, bar_y),
                               bar_w_total * ar_share/100, bar_h,
                               facecolor=OKABE["vermilion"],
                               edgecolor="black", linewidth=0.8))
    ax_h1.text(ar_x + bar_w_total*ar_share/200, bar_y - 0.4,
               f"AR\n~{ar_share}%", ha="center", va="top",
               fontsize=7, color=OKABE["vermilion"], fontweight="bold")

    # Mechanism explanation
    ax_h1.text(5, 5.3,
               "Mechanism:",
               ha="center", va="center", fontsize=9, fontweight="bold")
    ax_h1.text(5, 4.6,
               "More EN training\n→ broader EN prior\n"
               "→ more confident\n   EN fabrication",
               ha="center", va="center", fontsize=8.5,
               linespacing=1.3,
               bbox=dict(boxstyle="round,pad=0.4",
                         facecolor="#FFF7E6",
                         edgecolor=OKABE["orange"]))

    # Test
    ax_h1.text(5, 2.0, "Test: Vary BACKBONE\n(more vs less EN-heavy)",
               ha="center", va="center", fontsize=8, style="italic",
               color="#444")
    ax_h1.text(5, 0.8, "Predicts: less EN-heavy\nbackbone → smaller gap",
               ha="center", va="center", fontsize=7.5, color="#666",
               bbox=dict(boxstyle="round,pad=0.3",
                         facecolor="#fafafa", edgecolor="#ccc"))

    # =========================================================================
    # TOP-RIGHT: H2 — Translation effort
    # =========================================================================
    ax_h2 = fig.add_subplot(gs[0, 2])
    ax_h2.set_xlim(0, 10)
    ax_h2.set_ylim(0, 10)
    ax_h2.axis("off")

    ax_h2.text(5, 9.4, "(C) H2: Translation effort",
               ha="center", va="center", fontsize=10, fontweight="bold",
               color=OKABE["blue"])

    # Two arrows: EN context → EN reply (short) vs EN context → AR reply (long)
    # EN context → EN
    ax_h2.add_patch(FancyBboxPatch(
        (0.4, 6.7), 2.0, 1.1,
        boxstyle="round,pad=0.05",
        facecolor=OKABE["blue"], alpha=0.3,
        edgecolor=OKABE["blue"], linewidth=1.4))
    ax_h2.text(1.4, 7.25, "EN\ncontext", ha="center", va="center",
               fontsize=8.5, fontweight="bold")

    ax_h2.add_patch(FancyBboxPatch(
        (7.6, 6.7), 2.0, 1.1,
        boxstyle="round,pad=0.05",
        facecolor=OKABE["blue"], alpha=0.7,
        edgecolor=OKABE["blue"], linewidth=1.4))
    ax_h2.text(8.6, 7.25, "EN\nreply", ha="center", va="center",
               fontsize=8.5, fontweight="bold", color="white")

    a1 = FancyArrowPatch((2.4, 7.25), (7.6, 7.25),
                         arrowstyle="->", mutation_scale=14,
                         linewidth=1.4, color=OKABE["blue"])
    ax_h2.add_patch(a1)
    ax_h2.text(5, 7.7, "low transformation\n→ free to extend",
               ha="center", va="bottom", fontsize=7,
               color=OKABE["blue"], style="italic")

    # EN context → AR
    ax_h2.add_patch(FancyBboxPatch(
        (0.4, 4.9), 2.0, 1.1,
        boxstyle="round,pad=0.05",
        facecolor=OKABE["blue"], alpha=0.3,
        edgecolor=OKABE["blue"], linewidth=1.4))
    ax_h2.text(1.4, 5.45, "EN\ncontext", ha="center", va="center",
               fontsize=8.5, fontweight="bold")

    ax_h2.add_patch(FancyBboxPatch(
        (7.6, 4.9), 2.0, 1.1,
        boxstyle="round,pad=0.05",
        facecolor=OKABE["vermilion"], alpha=0.7,
        edgecolor=OKABE["vermilion"], linewidth=1.4))
    ax_h2.text(8.6, 5.45, "AR\nreply", ha="center", va="center",
               fontsize=8.5, fontweight="bold", color="white")

    a2 = FancyArrowPatch((2.4, 5.45), (7.6, 5.45),
                         arrowstyle="->", mutation_scale=14,
                         linewidth=1.4, color=OKABE["vermilion"])
    ax_h2.add_patch(a2)
    ax_h2.text(5, 5.9, "translation cost\n→ stays close to source",
               ha="center", va="bottom", fontsize=7,
               color=OKABE["vermilion"], style="italic")

    ax_h2.text(5, 3.4,
               "Mechanism:",
               ha="center", va="center", fontsize=9, fontweight="bold")
    ax_h2.text(5, 2.7,
               "Translation effort acts\nas implicit grounding\nconstraint",
               ha="center", va="center", fontsize=8.5,
               linespacing=1.3,
               bbox=dict(boxstyle="round,pad=0.4",
                         facecolor="#FFF7E6",
                         edgecolor=OKABE["orange"]))

    ax_h2.text(5, 0.8,
               "Test: Vary CONTEXT lang\nindependently of QUERY lang",
               ha="center", va="center", fontsize=7.5, color="#666",
               bbox=dict(boxstyle="round,pad=0.3",
                         facecolor="#fafafa", edgecolor="#ccc"))

    # =========================================================================
    # BOTTOM-LEFT: H3 — Embedding-space bias
    # =========================================================================
    ax_h3 = fig.add_subplot(gs[1, 0])
    ax_h3.set_xlim(0, 10)
    ax_h3.set_ylim(0, 10)
    ax_h3.axis("off")

    ax_h3.text(5, 9.4, "(D) H3: Embedding bias (NEW)",
               ha="center", va="center", fontsize=10, fontweight="bold",
               color=OKABE["blue"])

    # Schematic embedding space visualization
    # Center: query
    # English passages cluster closer than Arabic passages
    np.random.seed(7)
    cx, cy = 5, 5.5
    # English passages (closer)
    en_x = np.random.normal(cx, 0.6, 5) + np.random.uniform(-0.3, 0.3, 5)
    en_y = np.random.normal(cy, 0.5, 5) + np.random.uniform(-0.3, 0.3, 5)
    ax_h3.scatter(en_x, en_y, s=70, c=OKABE["blue"], alpha=0.7,
                  edgecolor="black", linewidth=0.6, label="EN passages",
                  zorder=3)
    # Arabic passages (further)
    ar_x = np.random.normal(cx, 1.3, 5)
    ar_y = np.random.normal(cy, 1.3, 5)
    ax_h3.scatter(ar_x, ar_y, s=70, c=OKABE["vermilion"], alpha=0.6,
                  edgecolor="black", linewidth=0.6, label="AR passages",
                  zorder=3)
    # Query at center
    ax_h3.scatter([cx], [cy], s=180, c=OKABE["green"],
                  marker="*", edgecolor="black", linewidth=1.0,
                  label="EN query", zorder=4)
    # Concentric retrieval rings
    for r in [0.7, 1.4, 2.1]:
        theta = np.linspace(0, 2*np.pi, 60)
        ax_h3.plot(cx + r*np.cos(theta), cy + r*np.sin(theta),
                   "--", color="#888", linewidth=0.6, alpha=0.5)

    ax_h3.text(5, 7.8,
               "Schematic: BGE-M3 embedding neighborhood",
               ha="center", va="center", fontsize=7.5, style="italic",
               color="#555")
    ax_h3.legend(loc="lower right", fontsize=7, frameon=True)
    ax_h3.text(5, 2.7,
               "Mechanism: bias toward retrieving\n"
               "EN passages → more confident\n"
               "(but less correct) retrieval\n"
               "→ more pull-through hallucination",
               ha="center", va="center", fontsize=8,
               linespacing=1.3,
               bbox=dict(boxstyle="round,pad=0.4",
                         facecolor="#FFF7E6",
                         edgecolor=OKABE["orange"]))
    ax_h3.text(5, 0.6,
               "Test: per-language analysis of\n"
               "retrieval-similarity distributions",
               ha="center", va="center", fontsize=7.5, color="#666",
               bbox=dict(boxstyle="round,pad=0.3",
                         facecolor="#fafafa", edgecolor="#ccc"))

    # =========================================================================
    # BOTTOM-MIDDLE+RIGHT: Experimental design table
    # =========================================================================
    ax_design = fig.add_subplot(gs[1, 1:])
    ax_design.set_xlim(0, 14)
    ax_design.set_ylim(0, 10)
    ax_design.axis("off")
    ax_design.text(7, 9.4,
                   "(E) Distinguishing experiments — what would falsify each hypothesis",
                   ha="center", va="center",
                   fontsize=10, fontweight="bold", color=OKABE["blue"])

    # Table layout
    headers = ["", "H1 active",
               "H2 active", "H3 active", "Diagnostic"]
    col_x = [0.4, 3.5, 6.5, 9.5, 12.0]
    rows = [
        ("Vary backbone\n(EN-heavy vs Balanced)",
         "gap shrinks", "gap unchanged", "gap unchanged",
         "isolates H1"),
        ("Vary context language\n(EN ctx → AR query etc)",
         "gap unchanged", "gap shrinks", "gap unchanged",
         "isolates H2"),
        ("Per-language retrieval\nsimilarity audit",
         "no signal", "no signal",
         "EN tighter", "isolates H3"),
        ("Inject parallel context\n(identical EN + AR)",
         "gap unchanged", "gap shrinks", "gap shrinks",
         "joint H2/H3"),
    ]

    # Header
    for i, h in enumerate(headers):
        ax_design.text(col_x[i], 8.4, h,
                       ha="left", va="center",
                       fontsize=9, fontweight="bold", color="#333")
    ax_design.plot([0.3, 13.7], [8.05, 8.05], color="#888", linewidth=0.8)

    # Body rows
    for r_idx, row in enumerate(rows):
        y = 7.5 - r_idx * 1.45
        # Row label
        ax_design.text(col_x[0], y, row[0],
                       ha="left", va="center", fontsize=8.5,
                       fontweight="bold", color="#222")
        # H1, H2, H3 cells with color coding
        for c_idx, (cell_x, cell_val) in enumerate(zip(col_x[1:4], row[1:4])):
            color = "#222"
            weight = "normal"
            if "shrinks" in cell_val:
                color = OKABE["green"]
                weight = "bold"
            elif "unchanged" in cell_val:
                color = OKABE["vermilion"]
            elif "tighter" in cell_val:
                color = OKABE["green"]
                weight = "bold"
            ax_design.text(cell_x, y, cell_val,
                           ha="left", va="center",
                           fontsize=8.5, color=color,
                           fontweight=weight)
        # Diagnostic
        ax_design.text(col_x[4], y, row[4],
                       ha="left", va="center",
                       fontsize=8.5, style="italic", color=OKABE["blue"])

    # Footer
    ax_design.text(7, 0.6,
                   "Implication: each hypothesis maps to a distinct controlled "
                   "experiment.\n"
                   "Future work can prosecute these in sequence.",
                   ha="center", va="center", fontsize=8.5,
                   style="italic", color="#444",
                   bbox=dict(boxstyle="round,pad=0.4",
                             facecolor="#fafafa", edgecolor="#ccc"))

    # Save
    out = Path("figures_v5/fig14_language_hypotheses.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out)
    plt.close()
    print(f"[fig14] saved: {out}")


if __name__ == "__main__":
    main()
