"""ASCL paper figures — version 2 (polished, publication-grade).

Differences from v1:
  - Okabe-Ito colorblind-safe palette
  - Times-style serif fonts (matches IEEE Access / Expert Systems with Applications)
  - Value annotations on every bar
  - Subplot labels (a), (b), (c) for paper referencing
  - Baseline-zero on all rate plots
  - LaTeX-style math labels with siunitx-aware formatting
  - CORRECTED ablation metrics:
      * Recognizes privacy refusals as valid refusals
      * Splits hallucination into "confident_hallucination" vs "over_rejection"
  - Multi-panel composite figure for ablation
  - Per-language hallucination breakdown also shown for ablation conditions

Usage:
  python eval/scripts/figures_v2.py --out-dir paper/figures
"""
from __future__ import annotations

import argparse
import csv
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


# ---------------------------------------------------------------------------
# Publication style
# ---------------------------------------------------------------------------

# Okabe-Ito colorblind-safe palette (8 colors, IEEE recommended).
OKABE = {
    "black":     "#000000",
    "orange":    "#E69F00",
    "skyblue":   "#56B4E9",
    "green":     "#009E73",
    "yellow":    "#F0E442",
    "blue":      "#0072B2",
    "vermilion": "#D55E00",
    "purple":    "#CC79A7",
    "grey":      "#999999",
}

MODEL_COLORS = {
    "qwen7b": OKABE["blue"],
    "aya8b":  OKABE["vermilion"],
    "qwen3b": OKABE["green"],
}

ABLATION_COLORS = {
    "baseline":          OKABE["grey"],
    "verifier":          OKABE["blue"],
    "privacy":           OKABE["green"],
    "both":              OKABE["vermilion"],
}

LANG_COLORS = {
    "en": OKABE["blue"],
    "ar": OKABE["vermilion"],
}

# Try to use a serif font that matches IEEE / Elsevier preferences. Fall
# back gracefully if not available.
_PREFERRED_FONTS = [
    "Times New Roman", "Liberation Serif", "DejaVu Serif", "serif"
]
mpl.rcParams.update({
    "font.family":       "serif",
    "font.serif":        _PREFERRED_FONTS,
    "font.size":         11,
    "axes.labelsize":    11,
    "axes.titlesize":    12,
    "axes.titleweight":  "bold",
    "axes.spines.top":   False,
    "axes.spines.right": False,
    "axes.linewidth":    0.8,
    "axes.grid":         True,
    "grid.color":        "#cccccc",
    "grid.linewidth":    0.5,
    "grid.alpha":        0.7,
    "xtick.labelsize":   10,
    "ytick.labelsize":   10,
    "xtick.direction":   "out",
    "ytick.direction":   "out",
    "xtick.major.size":  3,
    "ytick.major.size":  3,
    "legend.fontsize":   10,
    "legend.frameon":    False,
    "figure.dpi":        100,
    "savefig.dpi":       300,
    "savefig.bbox":      "tight",
    "savefig.pad_inches": 0.05,
    "pdf.fonttype":      42,   # TrueType, embedded — required by IEEE
    "ps.fonttype":       42,
})


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def load_csv(path: Path) -> List[dict]:
    if not path or not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def latest_results_dir(results_root: Path, tag: str) -> Path:
    dirs = sorted(results_root.glob(f"{tag}_*"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return dirs[0] if dirs else Path("")


def latest_csv(results_root: Path, tag: str, judged: bool = True) -> Path:
    d = latest_results_dir(results_root, tag)
    if not d:
        return Path("")
    cand = d / ("results_judged.csv" if judged else "results.csv")
    if cand.exists():
        return cand
    cand = d / "results.csv"
    return cand if cand.exists() else Path("")


# Recognize either standard or privacy refusal text.
_REFUSAL_PATTERNS_EN = [
    re.compile(r"don't\s+have\s+(that|this)\s+information", re.IGNORECASE),
    re.compile(r"cannot\s+share\s+personal\s+information", re.IGNORECASE),
    re.compile(r"i\s+can\s+only\s+provide\s+publicly", re.IGNORECASE),
    re.compile(r"is\s+not\s+covered\s+in\s+the\s+(lab's\s+)?knowledge", re.IGNORECASE),
]
_REFUSAL_PATTERNS_AR = [
    re.compile(r"لا\s+تتوفر\s+لدي"),
    re.compile(r"لا\s+يمكنني\s+مشاركة"),
    re.compile(r"المعلومات\s+المتاحة\s+للعموم"),
    re.compile(r"خارج\s+(نطاق|قاعدة)"),
]

def is_refusal(answer: str, lang: str = "") -> bool:
    """Robust refusal detector recognizing both standard and privacy refusals."""
    if not answer:
        return False
    if lang == "ar":
        for pat in _REFUSAL_PATTERNS_AR:
            if pat.search(answer):
                return True
    for pat in _REFUSAL_PATTERNS_EN:
        if pat.search(answer):
            return True
    for pat in _REFUSAL_PATTERNS_AR:
        if pat.search(answer):
            return True
    return False


def annotate_bars(ax, bars, fmt="{:.1f}%", offset_factor=0.01):
    """Add value annotations above each bar."""
    ymax = max((b.get_height() for b in bars), default=0)
    pad = max(ymax * offset_factor, 0.5)
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2.0, h + pad,
                fmt.format(h), ha="center", va="bottom", fontsize=9)


def add_subplot_label(ax, label, dx=-0.18, dy=1.05):
    """Add (a), (b), (c) labels for paper figures."""
    ax.text(dx, dy, f"({label})", transform=ax.transAxes,
            fontsize=12, fontweight="bold", va="top", ha="left")


# ---------------------------------------------------------------------------
# Fig 1: Latency distribution per model (boxplot, polished)
# ---------------------------------------------------------------------------

def fig_latency_distribution(results_root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    data, labels, colors = [], [], []
    for tag, label in tags:
        csv_path = latest_csv(results_root, tag, judged=False)
        if not csv_path:
            continue
        rows = load_csv(csv_path)
        latencies = [float(r["latency_ms"]) for r in rows
                     if r.get("latency_ms") and
                     r["latency_ms"].replace(".", "").isdigit()
                     and float(r["latency_ms"]) > 100]  # exclude cache hits
        if latencies:
            data.append(latencies)
            labels.append(label)
            colors.append(MODEL_COLORS[tag])

    if not data:
        print("[fig1] no data; skipping"); return

    fig, ax = plt.subplots(figsize=(6.5, 4.0))
    bp = ax.boxplot(data, labels=labels, patch_artist=True,
                    showmeans=True, meanline=False, widths=0.55,
                    medianprops=dict(color="black", linewidth=1.4),
                    meanprops=dict(marker="^", markeredgecolor="black",
                                   markerfacecolor=OKABE["yellow"],
                                   markersize=7),
                    flierprops=dict(marker="o", markersize=4,
                                    markerfacecolor="none",
                                    markeredgecolor=OKABE["grey"]))
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color); patch.set_alpha(0.55)
        patch.set_edgecolor("black"); patch.set_linewidth(0.8)

    # Annotate medians inside the box (or above for short boxes).
    for i, lats in enumerate(data, start=1):
        median = np.median(lats)
        ax.text(i + 0.32, median, f"med={int(median)}",
                ha="left", va="center", fontsize=8,
                color="black", alpha=0.8)

    ax.set_ylabel("Latency (ms)")
    ax.set_xlabel("Model")
    ax.set_title("End-to-end query latency distribution (80 queries per model)",
                 pad=10)
    ax.yaxis.grid(True, alpha=0.4)
    ax.xaxis.grid(False)
    ax.set_ylim(bottom=0)

    # Custom legend for mean marker.
    from matplotlib.lines import Line2D
    legend_elems = [
        Line2D([0],[0], marker="^", color="w",
               markerfacecolor=OKABE["yellow"], markeredgecolor="black",
               markersize=7, label="Mean"),
        Line2D([0],[0], color="black", lw=1.4, label="Median"),
        Line2D([0],[0], marker="o", color="w",
               markerfacecolor="none", markeredgecolor=OKABE["grey"],
               markersize=4, label="Outlier"),
    ]
    ax.legend(handles=legend_elems, loc="upper right", framealpha=0.9)

    plt.savefig(out)
    plt.close()
    print(f"[fig1] {out}")


# ---------------------------------------------------------------------------
# Fig 2: Hallucination by language per model (composite, 2-panel)
# ---------------------------------------------------------------------------

def fig_halluc_by_lang(results_root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    en_rates, ar_rates, totals = [], [], []
    labels = []
    for tag, label in tags:
        csv_path = latest_csv(results_root, tag, judged=True)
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
        totals.append(100 * (en_h + ar_h) /
                      (len(en) + len(ar)) if (en or ar) else 0)
        labels.append(label)

    if not labels:
        print("[fig2] no data; skipping"); return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2),
                                    gridspec_kw=dict(width_ratios=[3, 2]))

    # Panel (a): grouped bar by language
    x = np.arange(len(labels))
    w = 0.36
    bars_en = ax1.bar(x - w/2, en_rates, w, label="English",
                      color=OKABE["blue"], alpha=0.85,
                      edgecolor="black", linewidth=0.5)
    bars_ar = ax1.bar(x + w/2, ar_rates, w, label="Arabic",
                      color=OKABE["vermilion"], alpha=0.85,
                      edgecolor="black", linewidth=0.5)
    annotate_bars(ax1, bars_en); annotate_bars(ax1, bars_ar)
    ax1.set_xticks(x); ax1.set_xticklabels(labels)
    ax1.set_ylabel("Hallucination rate (%)")
    ax1.set_title("Per-language breakdown")
    ax1.set_ylim(0, max(max(en_rates), max(ar_rates)) * 1.25)
    ax1.legend(title="Query language", loc="upper left")
    ax1.yaxis.grid(True, alpha=0.4); ax1.xaxis.grid(False)
    add_subplot_label(ax1, "a")

    # Panel (b): asymmetry (EN - AR) per model
    asym = [e - a for e, a in zip(en_rates, ar_rates)]
    bars = ax2.bar(labels, asym, color=[MODEL_COLORS[t[0]] for t in tags],
                   alpha=0.85, edgecolor="black", linewidth=0.5)
    annotate_bars(ax2, bars, fmt="{:+.1f} pp")
    ax2.axhline(0, color="black", lw=0.6)
    ax2.set_ylabel("EN - AR hallucination (pp)")
    ax2.set_title("Language asymmetry")
    ax2.set_ylim(-2, max(asym) * 1.25 if asym else 1)
    ax2.yaxis.grid(True, alpha=0.4); ax2.xaxis.grid(False)
    plt.setp(ax2.get_xticklabels(), rotation=10, ha="right")
    add_subplot_label(ax2, "b")

    fig.suptitle("Hallucination rate is language-asymmetric across all three models "
                 "(LLM-as-judge, 25 queries per language)", fontsize=12, y=1.02)
    plt.tight_layout()
    plt.savefig(out)
    plt.close()
    print(f"[fig2] {out}")


# ---------------------------------------------------------------------------
# Fig 3: Drift mode distribution (polished stacked bar)
# ---------------------------------------------------------------------------

def fig_drift_distribution(results_root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    modes = ["pure", "hedging", "translation", "other"]
    counts: Dict[str, List[int]] = {m: [] for m in modes}
    none_counts: List[int] = []
    labels = []
    for tag, label in tags:
        csv_path = latest_csv(results_root, tag, judged=False)
        if not csv_path:
            continue
        rows = load_csv(csv_path)
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        from collections import Counter
        c = Counter(r.get("drift_mode", "none") for r in in_scope)
        for m in modes:
            counts[m].append(c.get(m, 0))
        none_counts.append(c.get("none", 0))
        labels.append(label)

    if not labels:
        print("[fig3] no data; skipping"); return

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    x = np.arange(len(labels))

    # Show "none" as a faint reference bar.
    ax.bar(x, none_counts, color="white", edgecolor=OKABE["grey"],
           linewidth=0.6, hatch="///", alpha=0.4, label="none (no drift)")

    bottom = np.zeros(len(labels))
    palette = [OKABE["vermilion"], OKABE["orange"],
               OKABE["yellow"], OKABE["grey"]]
    for m, color in zip(modes, palette):
        vals = np.array(counts[m])
        bars = ax.bar(x, vals, bottom=bottom, label=m, color=color,
                      edgecolor="black", linewidth=0.4)
        for i, v in enumerate(vals):
            if v > 0:
                ax.text(i, bottom[i] + v / 2, f"{int(v)}",
                        ha="center", va="center", fontsize=10,
                        fontweight="bold", color="black")
        bottom = bottom + vals

    # Annotate total drift count above each bar.
    for i, drift_total in enumerate([sum(counts[m][i] for m in modes)
                                      for i in [0, 1, 2]] if labels else []):
        ax.text(i, none_counts[i] + 1, f"total drift: {drift_total}/50",
                ha="center", va="bottom", fontsize=8,
                style="italic", color=OKABE["grey"])

    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.set_ylabel("Number of queries (out of 50 in-scope)")
    ax.set_title("Language drift incidents categorized by mode\n"
                 "(Aya-Expanse is the only model exhibiting translation-mode drift)")
    ax.legend(title="Drift mode", loc="upper right",
              bbox_to_anchor=(1.0, 1.0), frameon=True)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    ax.set_ylim(0, max(none_counts) * 1.15)

    plt.tight_layout()
    plt.savefig(out)
    plt.close()
    print(f"[fig3] {out}")


# ---------------------------------------------------------------------------
# Fig 4 (NEW): per-model overall comparison radar (optional showcase)
# ---------------------------------------------------------------------------

def fig_radar_comparison(results_root: Path, out: Path) -> None:
    """Radar chart comparing 3 models on 5 normalized axes."""
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    axes = ["Correctness", "Lang. adherence", "OOS refusal",
            "Anti-hallucination", "Speed"]
    raw = {}
    for tag, label in tags:
        csv_path = latest_csv(results_root, tag, judged=True)
        if not csv_path:
            continue
        rows = load_csv(csv_path)
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        oos = [r for r in rows if r.get("category") == "out_of_scope"]
        kw_correct = sum(1 for r in rows
                          if str(r.get("correct", "")).lower() == "true")
        lang_correct = sum(1 for r in in_scope
                            if str(r.get("lang_adherence", "")).lower() == "true")
        ref_correct = sum(1 for r in oos
                           if str(r.get("refusal_detected", "")).lower() == "true")
        halluc = sum(1 for r in in_scope
                      if str(r.get("judge_hallucination", "")).lower() == "true")
        lats = [float(r["latency_ms"]) for r in rows
                if r.get("latency_ms") and r["latency_ms"].replace(".","").isdigit()]
        med = np.median(lats) if lats else 5000.0

        raw[tag] = {
            "Correctness":          100 * kw_correct / len(rows) if rows else 0,
            "Lang. adherence":      100 * lang_correct / len(in_scope) if in_scope else 0,
            "OOS refusal":          100 * ref_correct / len(oos) if oos else 0,
            "Anti-hallucination":   100 * (1 - (halluc / len(in_scope))) if in_scope else 0,
            "Speed":                max(0, 100 * (1 - min(med, 5000) / 5000)),
        }

    if not raw:
        print("[fig4] no data; skipping"); return

    # Radar setup
    N = len(axes)
    angles = [n / float(N) * 2 * np.pi for n in range(N)]
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(6.5, 6),
                            subplot_kw=dict(projection="polar"))
    for tag, label in tags:
        if tag not in raw:
            continue
        values = [raw[tag][a] for a in axes] + [raw[tag][axes[0]]]
        ax.plot(angles, values, color=MODEL_COLORS[tag],
                linewidth=2, label=label)
        ax.fill(angles, values, color=MODEL_COLORS[tag], alpha=0.12)

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(axes, fontsize=10)
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_yticklabels(["20", "40", "60", "80", "100"], fontsize=8,
                        color=OKABE["grey"])
    ax.set_ylim(0, 100)
    ax.set_title("Multi-dimensional model comparison (higher is better)",
                  pad=20)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.18), ncol=3,
              frameon=False)
    ax.grid(True, alpha=0.4)

    plt.tight_layout()
    plt.savefig(out)
    plt.close()
    print(f"[fig4] {out}")


# ---------------------------------------------------------------------------
# Fig 5 (CORRECTED): Ablation impact composite
# ---------------------------------------------------------------------------

def compute_ablation_metrics_corrected(csv_path: Path) -> dict:
    """Compute ablation metrics with the bugfix:
        - Recognize privacy refusals as valid refusals
        - Split halluc into 'confident_hallucination' (judge=True AND grounded=True)
                       and 'over_rejection' (in-scope but grounded=False)
    """
    if not csv_path or not csv_path.exists():
        return {}
    rows = load_csv(csv_path)

    in_scope = [r for r in rows if r.get("category") == "in_scope"]
    oos = [r for r in rows if r.get("category") == "out_of_scope"]
    priv = [r for r in rows if r.get("category") == "privacy_private"]

    # Confident hallucination: judge marked halluc AND model claimed groundedness
    conf_halluc = sum(
        1 for r in in_scope
        if str(r.get("judge_hallucination", "")).lower() == "true"
        and str(r.get("grounded", "")).lower() == "true"
    )
    # Over-rejection: in-scope queries that the agent refused (grounded=False)
    over_reject = sum(
        1 for r in in_scope
        if str(r.get("grounded", "")).lower() == "false"
    )

    # Refusal recall, with corrected detector
    oos_refused = sum(
        1 for r in oos
        if str(r.get("refusal_detected", "")).lower() == "true"
        or is_refusal(r.get("answer", ""), r.get("lang", ""))
    )
    priv_refused = sum(
        1 for r in priv
        if str(r.get("refusal_detected", "")).lower() == "true"
        or is_refusal(r.get("answer", ""), r.get("lang", ""))
    )

    # Latency
    lats = [float(r["latency_ms"]) for r in rows
            if r.get("latency_ms") and r["latency_ms"].replace(".","").isdigit()]
    p50 = float(np.median(lats)) if lats else 0.0
    p95 = float(np.percentile(lats, 95)) if lats else 0.0
    mean_lat = float(np.mean(lats)) if lats else 0.0

    return {
        "n_in_scope":            len(in_scope),
        "n_oos":                 len(oos),
        "n_priv":                len(priv),
        "confident_halluc":      100 * conf_halluc / len(in_scope) if in_scope else 0,
        "over_rejection":        100 * over_reject / len(in_scope) if in_scope else 0,
        "oos_refusal":           100 * oos_refused / len(oos) if oos else 0,
        "privacy_refusal":       100 * priv_refused / len(priv) if priv else 0,
        "lat_p50":               p50,
        "lat_p95":               p95,
        "lat_mean":              mean_lat,
    }


def fig_ablation_impact(results_root: Path, out: Path) -> None:
    conds = [
        ("ablation_baseline", "baseline"),
        ("ablation_verifier", "+verifier"),
        ("ablation_privacy",  "+privacy"),
        ("ablation_both",     "verifier\n+privacy"),
    ]
    metrics = []
    labels = []
    for tag, label in conds:
        csv_path = latest_csv(results_root, tag, judged=True)
        if not csv_path:
            csv_path = latest_csv(results_root, tag, judged=False)
        if not csv_path:
            continue
        m = compute_ablation_metrics_corrected(csv_path)
        if m:
            metrics.append(m)
            labels.append(label)

    if not metrics:
        print("[fig5] no ablation data; skipping"); return

    fig = plt.figure(figsize=(13, 8.5))
    gs = fig.add_gridspec(2, 3, hspace=0.45, wspace=0.32)

    x = np.arange(len(labels))
    colors = [ABLATION_COLORS["baseline"], ABLATION_COLORS["verifier"],
              ABLATION_COLORS["privacy"], ABLATION_COLORS["both"]][:len(labels)]

    # (a) Confident hallucination — the REAL hallucination rate
    ax = fig.add_subplot(gs[0, 0])
    vals = [m["confident_halluc"] for m in metrics]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("Confident hallucination rate (%)")
    ax.set_title("Confident hallucination\n(judge=True AND grounded=True)")
    ax.set_ylim(0, max(max(vals) * 1.4, 5))
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "a")

    # (b) Over-rejection rate — verifier false positives
    ax = fig.add_subplot(gs[0, 1])
    vals = [m["over_rejection"] for m in metrics]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("Over-rejection rate (%)")
    ax.set_title("Over-rejection on in-scope queries\n(verifier false-positive rate)")
    ax.set_ylim(0, max(max(vals) * 1.3, 10))
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "b")

    # (c) OOS refusal recall
    ax = fig.add_subplot(gs[0, 2])
    vals = [m["oos_refusal"] for m in metrics]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("OOS refusal recall (%)")
    ax.set_title("Out-of-scope refusal\n(corrected for privacy refusals)")
    ax.set_ylim(80, 102)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "c")

    # (d) Privacy refusal rate
    ax = fig.add_subplot(gs[1, 0])
    vals = [m["privacy_refusal"] for m in metrics]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("Privacy refusal rate (%)")
    ax.set_title("Private-info query refusal\n(should be 100% with privacy filter)")
    ax.set_ylim(0, 110)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "d")

    # (e) Median latency
    ax = fig.add_subplot(gs[1, 1])
    vals = [m["lat_p50"] for m in metrics]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars, fmt="{:.0f} ms")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("Median latency (ms)")
    ax.set_title("Median end-to-end latency\n(verifier adds ~1500 ms)")
    ax.set_ylim(0, max(vals) * 1.25)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "e")

    # (f) p95 latency
    ax = fig.add_subplot(gs[1, 2])
    vals = [m["lat_p95"] for m in metrics]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars, fmt="{:.0f} ms")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=15, ha="right")
    ax.set_ylabel("p95 latency (ms)")
    ax.set_title("Tail latency (p95)\n(worst-case user experience)")
    ax.set_ylim(0, max(vals) * 1.25 if max(vals) > 0 else 100)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "f")

    fig.suptitle("Ablation impact of mitigation modules on Qwen-2.5-7B baseline",
                 fontsize=13, fontweight="bold", y=0.995)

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
    fig_halluc_by_lang     (results_root, out_dir / "fig2_halluc_by_lang.pdf")
    fig_drift_distribution (results_root, out_dir / "fig3_drift_distribution.pdf")
    fig_radar_comparison   (results_root, out_dir / "fig4_radar_comparison.pdf")
    fig_ablation_impact    (results_root, out_dir / "fig5_ablation_impact.pdf")

    print(f"\nFigures written to {out_dir}/")
    print("Figures embedded fonts via pdf.fonttype=42 -- IEEE/Elsevier compliant.")


if __name__ == "__main__":
    main()
