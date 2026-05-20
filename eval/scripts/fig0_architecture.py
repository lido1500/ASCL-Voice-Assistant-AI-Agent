"""Generate Fig 0 — System architecture diagram (final, clean).

Vertical pipeline layout to give every stage its own row, eliminating
arrow-label vs box-text collisions. Designed for paper Figure 1 size.

Output: figures_v5/fig0_architecture.pdf
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib as mpl
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle


OKABE = {
    "black": "#000000", "orange": "#E69F00", "skyblue": "#56B4E9",
    "green": "#009E73", "yellow": "#F0E442", "blue": "#0072B2",
    "vermilion": "#D55E00", "purple": "#CC79A7", "grey": "#999999",
}

mpl.rcParams.update({
    "font.family": "serif", "font.size": 10,
    "savefig.dpi": 300, "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


def main():
    fig, ax = plt.subplots(figsize=(11, 11))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 14.5)
    ax.set_aspect("equal")
    ax.axis("off")

    # Title
    ax.text(6.5, 14.0,
            "ASCL AI Assistance Tool — System Architecture",
            ha="center", va="center", fontsize=14, fontweight="bold")
    ax.text(6.5, 13.55,
            "All stages run on a single NVIDIA Jetson AGX Orin 64GB; "
            "no cloud connectivity",
            ha="center", va="center", fontsize=9.5, style="italic",
            color="#444")

    # Hardware boundary
    hw = Rectangle((0.3, 0.4), 12.4, 12.7,
                   linewidth=1.2, edgecolor=OKABE["grey"],
                   facecolor="#fafafa", linestyle="--", zorder=0)
    ax.add_patch(hw)
    ax.text(0.55, 12.85, "NVIDIA Jetson AGX Orin (64 GB)",
            fontsize=8.5, color=OKABE["grey"], style="italic")

    # ================== Stage definitions ==================
    # Each stage: (cx, cy, label, sub, color, special)
    stages = [
        # Top: input
        (2.0, 11.6, "Visitor", "EN / AR speech",
         "#fff7e6", False),
        # Stage 1: VAD
        (6.5, 11.6, "1.  Voice Activity Detection",
         "Silero VAD identifies utterance boundaries",
         "#E0F4F8", False),
        # Stage 2: STT
        (6.5, 10.4, "2.  Speech-to-Text",
         "faster-whisper base, INT8 CPU  ->  text q + lang",
         "#E0F4F8", False),
        # Stage 3: Privacy classifier
        (6.5, 9.2, "3.  Privacy Intent Classifier",
         "3-tier (PUBLIC / INTERNAL / PRIVATE)  -  EN+AR regex patterns",
         "#FAE6E6", True),
        # Stage 4: Retrieval
        (6.5, 8.0, "4.  Retrieval",
         "BGE-M3 embeddings + ChromaDB top-k=6, cosine threshold 0.35",
         "#E8F4E0", False),
        # Stage 5: Tier filter
        (6.5, 6.8, "5.  Privacy-Aware Passage Filter",
         "removes passages whose tier exceeds user's tier",
         "#FAE6E6", False),
        # Stage 6: Primary LLM
        (6.5, 5.6, "6.  Primary Generation",
         "Qwen-2.5-7B q4_K_M via Ollama, strict bilingual persona prompt",
         "#F0E5FA", False),
        # Stage 7: Verifier (CENTERPIECE)
        (6.5, 4.4, "7.  Calibrated Grounding Verifier",
         "same Qwen-7B (cascaded VRAM) - reason override + threshold tau=0.85",
         "#FAE6E6", True),
        # Stage 8: TTS
        (6.5, 3.2, "8.  Refusal Arbitration + Piper TTS",
         "ar_JO-kareem / en_US-lessac voices",
         "#E0F4F8", False),
        # Stage 9: Speaker
        (6.5, 2.0, "9.  Speaker (PCM)",
         "audio out to visitor",
         "#E0F4F8", False),
    ]

    # Draw stages as wide boxes
    BOX_W = 7.0
    BOX_H = 0.85

    for cx, cy, label, sub, color, special in stages:
        if cx == 2.0:  # visitor box (smaller)
            w, h = 1.7, 0.85
        else:
            w, h = BOX_W, BOX_H
        x0 = cx - w/2
        y0 = cy - h/2
        box = FancyBboxPatch(
            (x0, y0), w, h,
            boxstyle="round,pad=0.02,rounding_size=0.06",
            linewidth=2.2 if special else 1.1,
            edgecolor=OKABE["vermilion"] if special else "black",
            facecolor=color, alpha=0.95)
        ax.add_patch(box)
        ax.text(cx, cy + 0.18, label,
                ha="center", va="center",
                fontsize=10, fontweight="bold")
        ax.text(cx, cy - 0.20, sub,
                ha="center", va="center",
                fontsize=7.8, style="italic", color="#333")

    # ================== Arrows between stages ==================
    # Visitor -> stage 1 (sideways)
    a = FancyArrowPatch(
        (2.85, 11.6), (3.0, 11.6),
        arrowstyle="->", mutation_scale=14, linewidth=1.4,
        color="black", zorder=4)
    ax.add_patch(a)

    # Each stage to next (vertical down)
    arrow_pairs = [
        (6.5, 11.18, 6.5, 10.83),  # 1->2
        (6.5,  9.98, 6.5,  9.63),  # 2->3
        (6.5,  8.78, 6.5,  8.43),  # 3->4
        (6.5,  7.58, 6.5,  7.23),  # 4->5
        (6.5,  6.38, 6.5,  6.03),  # 5->6
        (6.5,  5.18, 6.5,  4.83),  # 6->7
        (6.5,  3.98, 6.5,  3.63),  # 7->8
        (6.5,  2.78, 6.5,  2.43),  # 8->9
    ]
    for x1, y1, x2, y2 in arrow_pairs:
        a = FancyArrowPatch(
            (x1, y1), (x2, y2),
            arrowstyle="->", mutation_scale=12, linewidth=1.2,
            color="black", zorder=4)
        ax.add_patch(a)

    # PRIVATE short-circuit: stage 3 -> stage 8 (red)
    a = FancyArrowPatch(
        (10.05, 9.2), (10.7, 9.2),
        arrowstyle="-", mutation_scale=12, linewidth=1.6,
        color=OKABE["vermilion"], zorder=4)
    ax.add_patch(a)
    a = FancyArrowPatch(
        (10.7, 9.2), (10.7, 3.2),
        arrowstyle="-", mutation_scale=12, linewidth=1.6,
        color=OKABE["vermilion"], zorder=4)
    ax.add_patch(a)
    a = FancyArrowPatch(
        (10.7, 3.2), (10.05, 3.2),
        arrowstyle="->", mutation_scale=12, linewidth=1.6,
        color=OKABE["vermilion"], zorder=4)
    ax.add_patch(a)
    ax.text(11.0, 6.2, "PRIVATE\n-> refuse",
            ha="left", va="center",
            fontsize=8, color=OKABE["vermilion"],
            fontweight="bold", rotation=0)

    # Speaker -> Visitor (return path on the left)
    a = FancyArrowPatch(
        (3.0, 2.0), (1.0, 2.0),
        arrowstyle="-", mutation_scale=12, linewidth=1.4,
        color="#444", zorder=4)
    ax.add_patch(a)
    a = FancyArrowPatch(
        (1.0, 2.0), (1.0, 11.6),
        arrowstyle="-", mutation_scale=12, linewidth=1.4,
        color="#444", zorder=4)
    ax.add_patch(a)
    a = FancyArrowPatch(
        (1.0, 11.6), (1.15, 11.6),
        arrowstyle="->", mutation_scale=12, linewidth=1.4,
        color="#444", zorder=4)
    ax.add_patch(a)
    ax.text(0.7, 6.6, "audio out",
            ha="center", va="center",
            fontsize=8, color="#444",
            rotation=90, style="italic")

    # ================== FAQ cache (lateral, warm regime) ==================
    cache = FancyBboxPatch(
        (0.5, 4.0), 1.7, 0.85,
        boxstyle="round,pad=0.02,rounding_size=0.05",
        linewidth=1.0, edgecolor=OKABE["grey"],
        facecolor="#f0f0f0", linestyle="--")
    ax.add_patch(cache)
    ax.text(1.35, 4.55, "FAQ Cache",
            ha="center", va="center",
            fontsize=9, fontweight="bold")
    ax.text(1.35, 4.20, "256 / 1h TTL",
            ha="center", va="center",
            fontsize=7.5, style="italic", color="#555")

    # FAQ cache -> stage 8 directly (green for warm-cache regime)
    # Use a single curved arrow that bypasses verifier
    a = FancyArrowPatch(
        (2.2, 4.4), (2.8, 3.2),
        arrowstyle="->", mutation_scale=12, linewidth=1.3,
        color=OKABE["green"],
        connectionstyle="arc3,rad=-0.3", zorder=4)
    ax.add_patch(a)
    ax.text(0.55, 3.45, "warm cache hit\n(bypasses verifier)",
            ha="left", va="center",
            fontsize=7.5, color=OKABE["green"],
            fontweight="bold")

    # ================== LEGEND ==================
    legend_x = 0.65
    legend_y = 1.4
    ax.text(legend_x, legend_y + 0.22, "Legend:",
            fontsize=9, fontweight="bold")
    legend_items = [
        ("Audio I/O",            "#E0F4F8"),
        ("Privacy / Verifier",   "#FAE6E6"),
        ("Retrieval",            "#E8F4E0"),
        ("Generation",           "#F0E5FA"),
    ]
    for i, (lbl, color) in enumerate(legend_items):
        r = Rectangle((legend_x + (i % 2) * 1.6,
                       legend_y - (i // 2) * 0.32 - 0.07),
                      0.30, 0.20,
                      linewidth=0.8, edgecolor="black", facecolor=color)
        ax.add_patch(r)
        ax.text(legend_x + (i % 2) * 1.6 + 0.40,
                legend_y - (i // 2) * 0.32 + 0.03,
                lbl, fontsize=7.5, va="center")

    # Footer note (FastAPI server, etc.)
    ax.text(6.5, 0.7,
            "Top-level interface: FastAPI :8080  (kiosk web UI · /v1/chat · "
            "/healthz · /admin)\n"
            "Vector index: ChromaDB - 91 bilingual chunks - SQLite >= 3.45.2",
            ha="center", va="center", fontsize=7.5, style="italic",
            color="#555",
            bbox=dict(boxstyle="round,pad=0.4",
                      facecolor="#fafafa", edgecolor="#ccc"))

    # Save
    out = Path("figures_v5/fig0_architecture.pdf")
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out)
    plt.close()
    print(f"[fig0] saved: {out}")


if __name__ == "__main__":
    main()
