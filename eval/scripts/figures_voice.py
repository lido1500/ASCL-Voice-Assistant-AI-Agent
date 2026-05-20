"""Voice pipeline figures (Path C).

Generates Paper Figure 9 (voice-pipeline stage breakdown) and
Figure 10 (end-to-end voice latency CDF).

Usage:
  python eval/scripts/figures_voice.py --out-dir paper/figures_v5
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

try:
    import matplotlib.pyplot as plt
    import matplotlib as mpl
    import numpy as np
except ImportError:
    print("Need matplotlib + numpy", file=sys.stderr); sys.exit(1)


OKABE = {
    "black": "#000000", "orange": "#E69F00", "skyblue": "#56B4E9",
    "green": "#009E73", "yellow": "#F0E442", "blue": "#0072B2",
    "vermilion": "#D55E00", "purple": "#CC79A7", "grey": "#999999",
}

mpl.rcParams.update({
    "font.family": "serif", "font.size": 11,
    "axes.labelsize": 11, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#cccccc", "grid.linewidth": 0.5,
    "grid.alpha": 0.7, "savefig.dpi": 300, "savefig.bbox": "tight",
    "pdf.fonttype": 42, "ps.fonttype": 42,
})


_TIMESTAMP_RE = re.compile(r"^\d{8}-\d{6}$")


def latest_voice_dir(root: Path) -> Optional[Path]:
    candidates = []
    if not root.exists():
        return None
    for d in root.iterdir():
        if not d.is_dir(): continue
        if not d.name.startswith("voice_v2_"): continue
        suffix = d.name[len("voice_v2_"):]
        if _TIMESTAMP_RE.match(suffix):
            candidates.append(d)
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def load_voice_results(d: Path) -> List[dict]:
    p = d / "voice_results.csv"
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fig9_voice_breakdown(rows: List[dict], out: Path) -> None:
    """Stacked bar showing per-query stage breakdown (sorted by total)."""
    if not rows:
        print("[fig9] no rows"); return

    stages_keys = ["vad_ms", "stt_ms", "agent_total_ms", "tts_ms"]
    stage_labels = ["VAD", "STT (Whisper)", "Agent (LLM+RAG+verify)", "TTS (Piper)"]
    stage_colors = [OKABE["grey"], OKABE["green"], OKABE["blue"], OKABE["vermilion"]]

    sorted_rows = sorted(rows, key=lambda r: float(r.get("total_ms", 0)))
    n = len(sorted_rows)
    indices = np.arange(n)

    fig, ax = plt.subplots(figsize=(11, 5))
    bottom = np.zeros(n)
    for key, label, color in zip(stages_keys, stage_labels, stage_colors):
        vals = np.array([float(r.get(key, 0)) for r in sorted_rows])
        ax.bar(indices, vals, bottom=bottom, label=label,
               color=color, edgecolor="black", linewidth=0.3, alpha=0.85)
        bottom = bottom + vals

    qids = [r.get("query_id", "") for r in sorted_rows]
    ax.set_xticks(indices)
    ax.set_xticklabels(qids, rotation=70, ha="right", fontsize=7)
    ax.set_ylabel("Latency (ms)")
    ax.set_xlabel("Query ID (sorted by total latency)")
    ax.set_title("Voice pipeline latency breakdown by stage\n"
                 "(VAD → STT → agent → TTS, per query)")
    ax.legend(loc="upper left", frameon=True)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    plt.tight_layout()
    plt.savefig(out); plt.close(); print(f"[fig9] {out}")


def fig10_voice_cdf(rows: List[dict], out: Path) -> None:
    """End-to-end voice latency CDF, per language."""
    if not rows:
        print("[fig10] no rows"); return

    by_lang = {"en": [], "ar": []}
    for r in rows:
        lang = r.get("lang", "")
        try:
            t = float(r.get("total_ms", 0))
            if t > 0 and lang in by_lang:
                by_lang[lang].append(t)
        except ValueError:
            continue

    fig, ax = plt.subplots(figsize=(8, 5))
    colors = {"en": OKABE["blue"], "ar": OKABE["vermilion"]}
    labels = {"en": "English", "ar": "Arabic"}
    for lang, lats in by_lang.items():
        if not lats: continue
        lats_sorted = sorted(lats)
        cdf = np.arange(1, len(lats_sorted) + 1) / len(lats_sorted)
        ax.plot(lats_sorted, cdf, color=colors[lang],
                linewidth=2.0, label=f"{labels[lang]} (n={len(lats)})",
                marker="o", markersize=4)
        # Mark p50 and p95
        p50 = np.percentile(lats, 50)
        p95 = np.percentile(lats, 95)
        ax.axvline(p50, color=colors[lang], alpha=0.3, linestyle=":")
        ax.text(p50, 0.05, f"p50\n{p50:.0f}ms", color=colors[lang],
                fontsize=8, ha="right" if lang == "ar" else "left")

    # All combined
    all_lats = [t for lats in by_lang.values() for t in lats]
    if all_lats:
        p50 = np.percentile(all_lats, 50)
        p95 = np.percentile(all_lats, 95)
        ax.text(0.02, 0.92,
                f"Combined: p50 = {p50:.0f}ms, p95 = {p95:.0f}ms",
                transform=ax.transAxes, fontsize=10,
                bbox=dict(boxstyle="round", facecolor="white", alpha=0.8))

    ax.set_xlabel("End-to-end voice latency (ms)")
    ax.set_ylabel("Cumulative probability")
    ax.set_title("Voice pipeline end-to-end latency distribution\n"
                 "(voice in → voice out, by query language)")
    ax.legend(loc="lower right", frameon=True)
    ax.grid(True, alpha=0.4)
    ax.set_ylim(0, 1.05)
    plt.tight_layout()
    plt.savefig(out); plt.close(); print(f"[fig10] {out}")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--results-root", default="eval/results")
    p.add_argument("--out-dir", default="paper/figures_v5")
    p.add_argument("--input-dir", default=None,
                   help="Specific voice_v2_* directory to use (overrides auto-detect)")
    p.add_argument("--suffix", default="",
                   help="Suffix to append to figure filenames (e.g., '_warm', '_cold')")
    args = p.parse_args()

    root = Path(args.results_root)
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)

    if args.input_dir:
        voice_dir = Path(args.input_dir)
        if not voice_dir.exists():
            print(f"ERROR: {voice_dir} does not exist")
            return 1
    else:
        voice_dir = latest_voice_dir(root)
        if voice_dir is None:
            print(f"ERROR: no voice_v2_* directory found in {root}")
            print("Run run_voice_eval_v2.py first.")
            return 1
    print(f"[voice_figs] using {voice_dir}")
    rows = load_voice_results(voice_dir)
    if not rows:
        print(f"ERROR: no rows in {voice_dir}/voice_results.csv"); return 1

    fig9_voice_breakdown(rows, out / f"fig9_voice_breakdown{args.suffix}.pdf")
    fig10_voice_cdf     (rows, out / f"fig10_voice_cdf{args.suffix}.pdf")
    return 0


if __name__ == "__main__":
    sys.exit(main())
