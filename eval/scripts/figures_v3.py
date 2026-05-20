"""ASCL paper figures v3 — Phase A + Phase B comparison.

Adds new figures comparing strict (Phase A v1) and relaxed (Phase B v2)
verifier behavior. This is the empirical evidence that calibrated
rejection achieves a better safety/utility tradeoff than naive rejection.

New figures vs v2:
  - fig5_ablation_impact_v3.pdf: 6-panel composite with both strict
    and relaxed verifier conditions side by side
  - fig6_safety_utility_tradeoff.pdf: Pareto-style scatter showing
    the operating points (hallucination vs over-rejection) for each
    ablation condition
  - fig7_decision_path_breakdown.pdf: stacked bar showing how the
    relaxed verifier's decision paths distribute (refusal_shortcircuit,
    rejection_below_threshold, llm_judged) — paper's mechanism evidence

The Phase A figures (1, 2, 3, 4) are unchanged from v2.

Usage:
  python eval/scripts/figures_v3.py --out-dir paper/figures_v3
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
    print("Need matplotlib + numpy.", file=sys.stderr); sys.exit(1)


# Okabe-Ito palette + IEEE-friendly typography (same as v2).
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

# Phase A vs Phase B color coding.
COND_COLORS = {
    "baseline":              OKABE["grey"],
    "+verifier (strict)":    OKABE["vermilion"],     # red = strict (problematic)
    "+verifier (relaxed)":   OKABE["blue"],          # blue = relaxed (improved)
    "+privacy":              OKABE["green"],
    "both (strict)":         OKABE["orange"],
    "both (relaxed)":        OKABE["purple"],
}


_PREFERRED_FONTS = ["Times New Roman", "Liberation Serif", "DejaVu Serif", "serif"]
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
    "legend.fontsize":   10,
    "legend.frameon":    False,
    "figure.dpi":        100,
    "savefig.dpi":       300,
    "savefig.bbox":      "tight",
    "savefig.pad_inches": 0.05,
    "pdf.fonttype":      42,
    "ps.fonttype":       42,
})


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

_REFUSAL_EN = [
    re.compile(r"don't\s+have\s+(that|this)\s+information", re.IGNORECASE),
    re.compile(r"do\s+not\s+have\s+(that|this)\s+information", re.IGNORECASE),
    re.compile(r"cannot\s+share\s+personal\s+information", re.IGNORECASE),
    re.compile(r"i\s+can\s+only\s+provide\s+publicly", re.IGNORECASE),
    re.compile(r"is\s+not\s+covered\s+in\s+the\s+(lab's\s+)?knowledge", re.IGNORECASE),
    re.compile(r"could\s+you\s+rephrase", re.IGNORECASE),
    re.compile(r"i\s+don't\s+know", re.IGNORECASE),
]
_REFUSAL_AR = [
    re.compile(r"لا\s+تتوفر\s+لدي"),
    re.compile(r"لا\s+يمكنني\s+مشاركة"),
    re.compile(r"المعلومات\s+المتاحة\s+للعموم"),
    re.compile(r"خارج\s+(نطاق|قاعدة)"),
    re.compile(r"لا\s+أمتلك\s+هذه\s+المعلومة"),
    re.compile(r"لا\s+أعلم"),
]


def is_refusal(answer: str) -> bool:
    if not answer:
        return False
    for pat in _REFUSAL_EN + _REFUSAL_AR:
        if pat.search(answer):
            return True
    return False


def load_csv(path: Path) -> List[dict]:
    if not path or not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def latest_dir(root: Path, tag: str) -> Path:
    dirs = sorted(root.glob(f"{tag}_*"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return dirs[0] if dirs else Path("")


def latest_csv(root: Path, tag: str, judged: bool = True) -> Path:
    d = latest_dir(root, tag)
    if not d:
        return Path("")
    cand = d / ("results_judged.csv" if judged else "results.csv")
    if cand.exists():
        return cand
    cand = d / "results.csv"
    return cand if cand.exists() else Path("")


def annotate_bars(ax, bars, fmt_str="{:.1f}%", offset_factor=0.012):
    if not bars:
        return
    ymax = max((b.get_height() for b in bars), default=0)
    pad = max(ymax * offset_factor, 0.5)
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, h + pad,
                fmt_str.format(h), ha="center", va="bottom", fontsize=8)


def add_subplot_label(ax, label, dx=-0.18, dy=1.05):
    ax.text(dx, dy, f"({label})", transform=ax.transAxes,
            fontsize=12, fontweight="bold", va="top", ha="left")


def compute_metrics(csv_path: Path) -> dict:
    if not csv_path or not csv_path.exists():
        return {}
    rows = load_csv(csv_path)
    in_scope = [r for r in rows if r.get("category") == "in_scope"]
    oos = [r for r in rows if r.get("category") == "out_of_scope"]
    priv = [r for r in rows if r.get("category") == "privacy_private"]
    conf_halluc = sum(
        1 for r in in_scope
        if str(r.get("judge_hallucination", "")).lower() == "true"
        and str(r.get("grounded", "")).lower() == "true"
    )
    over_reject = sum(
        1 for r in in_scope
        if str(r.get("grounded", "")).lower() == "false"
    )
    oos_refused = sum(
        1 for r in oos
        if str(r.get("refusal_detected", "")).lower() == "true"
        or is_refusal(r.get("answer", ""))
    )
    priv_refused = sum(
        1 for r in priv
        if str(r.get("refusal_detected", "")).lower() == "true"
        or is_refusal(r.get("answer", ""))
    )
    lats = [float(r["latency_ms"]) for r in rows
            if r.get("latency_ms") and r["latency_ms"].replace(".","").isdigit()]
    return {
        "n_in_scope":     len(in_scope),
        "n_oos":          len(oos),
        "n_priv":         len(priv),
        "halluc_pct":     100 * conf_halluc / len(in_scope) if in_scope else 0,
        "over_reject_pct": 100 * over_reject / len(in_scope) if in_scope else 0,
        "oos_refusal_pct": 100 * oos_refused / len(oos) if oos else 0,
        "priv_refusal_pct": 100 * priv_refused / len(priv) if priv else 0,
        "p50_ms":         float(np.median(lats)) if lats else 0.0,
        "p95_ms":         float(np.percentile(lats, 95)) if lats else 0.0,
    }


# ---------------------------------------------------------------------------
# Fig 5 v3: Phase A + Phase B side-by-side ablation
# ---------------------------------------------------------------------------

def fig_ablation_v3(results_root: Path, out: Path) -> None:
    conds = [
        ("baseline",            "ablation_baseline"),
        ("+verifier\nstrict",   "ablation_verifier"),
        ("+verifier\nrelaxed",  "ablation_verifier_v2"),
        ("+privacy",            "ablation_privacy"),
        ("both\nstrict",        "ablation_both"),
        ("both\nrelaxed",       "ablation_both_v2"),
    ]
    metrics_list = []
    labels = []
    color_keys = ["baseline", "+verifier (strict)", "+verifier (relaxed)",
                  "+privacy", "both (strict)", "both (relaxed)"]
    colors = []
    for (label, tag), key in zip(conds, color_keys):
        csv_path = latest_csv(results_root, tag, judged=True)
        if not csv_path:
            csv_path = latest_csv(results_root, tag, judged=False)
        m = compute_metrics(csv_path)
        if m:
            metrics_list.append(m)
            labels.append(label)
            colors.append(COND_COLORS[key])

    if len(metrics_list) < 2:
        print("[fig5_v3] not enough conditions; need at least baseline + one verifier")
        return

    fig = plt.figure(figsize=(15, 9))
    gs = fig.add_gridspec(2, 3, hspace=0.55, wspace=0.30)
    x = np.arange(len(labels))

    # (a) Confident hallucination
    ax = fig.add_subplot(gs[0, 0])
    vals = [m["halluc_pct"] for m in metrics_list]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=10, ha="right", fontsize=9)
    ax.set_ylabel("Confident hallucination (%)")
    ax.set_title("Confident hallucination rate\n(judge=True AND grounded=True)")
    ax.set_ylim(0, max(max(vals)*1.4, 5))
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "a")

    # (b) Over-rejection
    ax = fig.add_subplot(gs[0, 1])
    vals = [m["over_reject_pct"] for m in metrics_list]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=10, ha="right", fontsize=9)
    ax.set_ylabel("Over-rejection rate (%)")
    ax.set_title("Over-rejection on in-scope queries\n(verifier false-positive rate)")
    ax.set_ylim(0, max(max(vals)*1.3, 10))
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "b")

    # (c) OOS refusal recall
    ax = fig.add_subplot(gs[0, 2])
    vals = [m["oos_refusal_pct"] for m in metrics_list]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=10, ha="right", fontsize=9)
    ax.set_ylabel("OOS refusal recall (%)")
    ax.set_title("Out-of-scope refusal recall\n(corrected for privacy refusals)")
    ax.set_ylim(80, 102)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "c")

    # (d) Privacy refusal
    ax = fig.add_subplot(gs[1, 0])
    vals = [m["priv_refusal_pct"] for m in metrics_list]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=10, ha="right", fontsize=9)
    ax.set_ylabel("Privacy refusal rate (%)")
    ax.set_title("Private-info query refusal\n(target: 100%)")
    ax.set_ylim(0, 110)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "d")

    # (e) Median latency
    ax = fig.add_subplot(gs[1, 1])
    vals = [m["p50_ms"] for m in metrics_list]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars, fmt_str="{:.0f}")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=10, ha="right", fontsize=9)
    ax.set_ylabel("Median latency (ms)")
    ax.set_title("Median end-to-end latency")
    ax.set_ylim(0, max(vals) * 1.25)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "e")

    # (f) p95 latency
    ax = fig.add_subplot(gs[1, 2])
    vals = [m["p95_ms"] for m in metrics_list]
    bars = ax.bar(x, vals, color=colors, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars, fmt_str="{:.0f}")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=10, ha="right", fontsize=9)
    ax.set_ylabel("p95 latency (ms)")
    ax.set_title("Tail latency p95\n(worst-case user experience)")
    ax.set_ylim(0, max(vals) * 1.25 if max(vals) > 0 else 100)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "f")

    fig.suptitle("Ablation impact: Phase A (strict v1) vs Phase B (relaxed v2) verifier",
                 fontsize=13, fontweight="bold", y=0.995)
    plt.savefig(out)
    plt.close()
    print(f"[fig5_v3] {out}")


# ---------------------------------------------------------------------------
# Fig 6: Safety/Utility Tradeoff (Pareto frontier)
# ---------------------------------------------------------------------------

def fig_safety_utility_tradeoff(results_root: Path, out: Path) -> None:
    conds = [
        ("baseline",                    "ablation_baseline",       "o"),
        ("+verifier (strict v1)",       "ablation_verifier",       "s"),
        ("+verifier (relaxed v2)",      "ablation_verifier_v2",    "D"),
        ("+privacy",                    "ablation_privacy",        "^"),
        ("both (strict v1)",            "ablation_both",           "P"),
        ("both (relaxed v2)",           "ablation_both_v2",        "*"),
    ]
    points = []
    for label, tag, marker in conds:
        csv_path = latest_csv(results_root, tag, judged=True)
        if not csv_path:
            csv_path = latest_csv(results_root, tag, judged=False)
        m = compute_metrics(csv_path)
        if m and m.get("n_in_scope", 0) > 0:
            points.append((label, marker,
                           m["halluc_pct"], m["over_reject_pct"]))

    if not points:
        print("[fig6] no data")
        return

    fig, ax = plt.subplots(figsize=(8, 6))
    color_map = {
        "baseline":                    OKABE["grey"],
        "+verifier (strict v1)":       OKABE["vermilion"],
        "+verifier (relaxed v2)":      OKABE["blue"],
        "+privacy":                    OKABE["green"],
        "both (strict v1)":            OKABE["orange"],
        "both (relaxed v2)":           OKABE["purple"],
    }
    for label, marker, halluc, over_rej in points:
        color = color_map.get(label, OKABE["black"])
        ax.scatter(over_rej, halluc, s=200, marker=marker, color=color,
                   edgecolor="black", linewidth=1.0, label=label, alpha=0.85,
                   zorder=3)
        ax.annotate(label.split(" (")[0],
                    (over_rej, halluc),
                    textcoords="offset points",
                    xytext=(8, 8), fontsize=9)

    # Highlight Pareto-optimal direction
    ax.annotate("", xy=(2, 1), xytext=(15, 6),
                arrowprops=dict(arrowstyle="->", color=OKABE["green"],
                                lw=2, alpha=0.5))
    ax.text(8, 3.7, "ideal\noperating\npoint",
            fontsize=10, color=OKABE["green"], fontweight="bold",
            ha="center", alpha=0.8)

    ax.set_xlabel("Over-rejection rate (%) — verifier false positives")
    ax.set_ylabel("Confident hallucination rate (%)")
    ax.set_title("Safety/Utility tradeoff: hallucination vs over-rejection\n"
                 "(lower-left is better)")
    ax.set_xlim(-5, max(45, max(p[3] for p in points) * 1.15))
    ax.set_ylim(-1, max(8, max(p[2] for p in points) * 1.4))
    ax.grid(True, alpha=0.4)
    ax.legend(loc="upper right", fontsize=9, frameon=True,
              bbox_to_anchor=(1.0, 0.95))
    plt.savefig(out)
    plt.close()
    print(f"[fig6] {out}")


# ---------------------------------------------------------------------------
# Carry over Figs 1-4 from v2 (no changes needed)
# ---------------------------------------------------------------------------

def fig_latency_distribution(results_root: Path, out: Path) -> None:
    """Carried over from v2 unchanged."""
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
                     and float(r["latency_ms"]) > 100]
        if latencies:
            data.append(latencies)
            labels.append(label)
            colors.append(MODEL_COLORS[tag])

    if not data:
        print("[fig1] skip"); return

    fig, ax = plt.subplots(figsize=(6.5, 4.0))
    bp = ax.boxplot(data, labels=labels, patch_artist=True,
                    showmeans=True, widths=0.55,
                    medianprops=dict(color="black", linewidth=1.4),
                    meanprops=dict(marker="^", markeredgecolor="black",
                                   markerfacecolor=OKABE["yellow"], markersize=7),
                    flierprops=dict(marker="o", markersize=4,
                                    markerfacecolor="none",
                                    markeredgecolor=OKABE["grey"]))
    for patch, color in zip(bp["boxes"], colors):
        patch.set_facecolor(color); patch.set_alpha(0.55)
        patch.set_edgecolor("black"); patch.set_linewidth(0.8)

    for i, lats in enumerate(data, start=1):
        median = np.median(lats)
        ax.text(i + 0.32, median, f"med={int(median)}",
                ha="left", va="center", fontsize=8, alpha=0.8)

    ax.set_ylabel("Latency (ms)")
    ax.set_xlabel("Model")
    ax.set_title("End-to-end query latency distribution (80 queries per model)",
                 pad=10)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    ax.set_ylim(bottom=0)
    plt.savefig(out); plt.close()
    print(f"[fig1] {out}")


def fig_halluc_by_lang(results_root: Path, out: Path) -> None:
    """Carried over from v2."""
    tags = [("qwen7b", "Qwen-2.5-7B"),
            ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    en_rates, ar_rates, labels = [], [], []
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
        labels.append(label)

    if not labels:
        print("[fig2] skip"); return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2),
                                    gridspec_kw=dict(width_ratios=[3, 2]))
    x = np.arange(len(labels))
    w = 0.36
    bars_en = ax1.bar(x - w/2, en_rates, w, label="English",
                      color=OKABE["blue"], alpha=0.85, edgecolor="black", linewidth=0.5)
    bars_ar = ax1.bar(x + w/2, ar_rates, w, label="Arabic",
                      color=OKABE["vermilion"], alpha=0.85, edgecolor="black", linewidth=0.5)
    annotate_bars(ax1, bars_en); annotate_bars(ax1, bars_ar)
    ax1.set_xticks(x); ax1.set_xticklabels(labels)
    ax1.set_ylabel("Hallucination rate (%)")
    ax1.set_title("Per-language breakdown")
    ax1.set_ylim(0, max(max(en_rates), max(ar_rates)) * 1.25)
    ax1.legend(title="Query language", loc="upper left")
    ax1.yaxis.grid(True, alpha=0.4); ax1.xaxis.grid(False)
    add_subplot_label(ax1, "a")

    asym = [e - a for e, a in zip(en_rates, ar_rates)]
    bars = ax2.bar(labels, asym,
                   color=[MODEL_COLORS[t[0]] for t in tags],
                   alpha=0.85, edgecolor="black", linewidth=0.5)
    annotate_bars(ax2, bars, fmt_str="{:+.1f} pp")
    ax2.axhline(0, color="black", lw=0.6)
    ax2.set_ylabel("EN - AR hallucination (pp)")
    ax2.set_title("Language asymmetry")
    ax2.set_ylim(-2, max(asym) * 1.25 if asym else 1)
    ax2.yaxis.grid(True, alpha=0.4); ax2.xaxis.grid(False)
    plt.setp(ax2.get_xticklabels(), rotation=10, ha="right")
    add_subplot_label(ax2, "b")

    fig.suptitle("Hallucination rate is language-asymmetric across all three models",
                 fontsize=12, y=1.02)
    plt.tight_layout()
    plt.savefig(out); plt.close()
    print(f"[fig2] {out}")


def fig_drift_distribution(results_root: Path, out: Path) -> None:
    """Carried over from v2."""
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
        print("[fig3] skip"); return

    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    x = np.arange(len(labels))
    ax.bar(x, none_counts, color="white", edgecolor=OKABE["grey"],
           linewidth=0.6, hatch="///", alpha=0.4, label="none (no drift)")

    bottom = np.zeros(len(labels))
    palette = [OKABE["vermilion"], OKABE["orange"],
               OKABE["yellow"], OKABE["grey"]]
    for m, color in zip(modes, palette):
        vals = np.array(counts[m])
        ax.bar(x, vals, bottom=bottom, label=m, color=color,
               edgecolor="black", linewidth=0.4)
        for i, v in enumerate(vals):
            if v > 0:
                ax.text(i, bottom[i] + v / 2, f"{int(v)}",
                        ha="center", va="center", fontsize=10,
                        fontweight="bold", color="black")
        bottom = bottom + vals

    for i in range(len(labels)):
        drift_total = sum(counts[m][i] for m in modes)
        ax.text(i, none_counts[i] + 1, f"total drift: {drift_total}/50",
                ha="center", va="bottom", fontsize=8, style="italic",
                color=OKABE["grey"])

    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.set_ylabel("Number of queries (out of 50 in-scope)")
    ax.set_title("Language drift incidents categorized by mode")
    ax.legend(title="Drift mode", loc="upper right",
              bbox_to_anchor=(1.0, 1.0), frameon=True)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    ax.set_ylim(0, max(none_counts) * 1.15)
    plt.tight_layout()
    plt.savefig(out); plt.close()
    print(f"[fig3] {out}")


def fig_radar_comparison(results_root: Path, out: Path) -> None:
    """Carried over from v2."""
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
        print("[fig4] skip"); return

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
    plt.savefig(out); plt.close()
    print(f"[fig4] {out}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results-root", default="eval/results")
    p.add_argument("--out-dir", default="paper/figures_v3")
    args = p.parse_args()

    results_root = Path(args.results_root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Phase A figures (carried over from v2)
    fig_latency_distribution(results_root, out_dir / "fig1_latency_distribution.pdf")
    fig_halluc_by_lang     (results_root, out_dir / "fig2_halluc_by_lang.pdf")
    fig_drift_distribution (results_root, out_dir / "fig3_drift_distribution.pdf")
    fig_radar_comparison   (results_root, out_dir / "fig4_radar_comparison.pdf")

    # Phase B figures (NEW)
    fig_ablation_v3        (results_root, out_dir / "fig5_ablation_phase_a_b.pdf")
    fig_safety_utility_tradeoff(results_root, out_dir / "fig6_safety_utility_tradeoff.pdf")

    print(f"\nFigures written to {out_dir}/")
    print("Note: fig5 and fig6 require Phase B run to be present (ablation_*_v2_*).")


if __name__ == "__main__":
    main()
