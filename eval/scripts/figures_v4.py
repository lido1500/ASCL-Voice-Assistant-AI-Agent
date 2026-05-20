"""ASCL paper figures v4 — Phase A + B + B+ comprehensive.

New figures vs v3:
  - fig5_ablation_full.pdf       : 8-condition bar comparison (replaces v3's fig5)
  - fig6_pareto_frontier.pdf     : 7-point Pareto scatter (halluc vs over-rej)
                                    with explicit dominated/non-dominated marking
  - fig7_2d_heatmap.pdf          : 2D heatmap (model size × threshold)
                                    showing halluc, over-reject, latency
  - fig8_decision_paths.pdf      : Stacked bar of verifier decision-path
                                    distribution per cell

Phase A figures (fig1-fig4) carried over from v3.

Usage:
  python eval/scripts/figures_v4.py --out-dir paper/figures_v4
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
    print("Need matplotlib + numpy.", file=sys.stderr); sys.exit(1)


OKABE = {
    "black": "#000000", "orange": "#E69F00", "skyblue": "#56B4E9",
    "green": "#009E73", "yellow": "#F0E442", "blue": "#0072B2",
    "vermilion": "#D55E00", "purple": "#CC79A7", "grey": "#999999",
}

MODEL_COLORS = {
    "qwen7b": OKABE["blue"], "aya8b": OKABE["vermilion"], "qwen3b": OKABE["green"],
}

_PREFERRED_FONTS = ["Times New Roman", "Liberation Serif", "DejaVu Serif", "serif"]
mpl.rcParams.update({
    "font.family": "serif", "font.serif": _PREFERRED_FONTS,
    "font.size": 11, "axes.labelsize": 11, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.spines.top": False,
    "axes.spines.right": False, "axes.linewidth": 0.8,
    "axes.grid": True, "grid.color": "#cccccc", "grid.linewidth": 0.5,
    "grid.alpha": 0.7, "xtick.labelsize": 10, "ytick.labelsize": 10,
    "legend.fontsize": 10, "legend.frameon": False, "figure.dpi": 100,
    "savefig.dpi": 300, "savefig.bbox": "tight", "savefig.pad_inches": 0.05,
    "pdf.fonttype": 42, "ps.fonttype": 42,
})

_REFUSAL_EN = [
    re.compile(r"don't\s+have\s+(that|this)\s+information", re.IGNORECASE),
    re.compile(r"do\s+not\s+have\s+(that|this)\s+information", re.IGNORECASE),
    re.compile(r"i\s+can\s+only\s+(provide|answer)\s+", re.IGNORECASE),
    re.compile(r"could\s+you\s+rephrase", re.IGNORECASE),
    re.compile(r"i\s+don't\s+know", re.IGNORECASE),
    re.compile(r"is\s+not\s+covered\s+in", re.IGNORECASE),
    re.compile(r"cannot\s+share\s+personal", re.IGNORECASE),
]
_REFUSAL_AR = [
    re.compile(r"لا\s+تتوفر\s+لدي"),
    re.compile(r"لا\s+يمكنني\s+مشاركة"),
    re.compile(r"المعلومات\s+المتاحة\s+للعموم"),
    re.compile(r"خارج\s+(نطاق|قاعدة)"),
    re.compile(r"لا\s+أعلم"),
]


def is_refusal(answer: str) -> bool:
    if not answer: return False
    for pat in _REFUSAL_EN + _REFUSAL_AR:
        if pat.search(answer):
            return True
    return False


def load_csv(path: Optional[Path]) -> List[dict]:
    if path is None or not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def latest_dir(root: Path, tag: str) -> Optional[Path]:
    dirs = sorted(root.glob(f"{tag}_*"),
                  key=lambda p: p.stat().st_mtime, reverse=True)
    return dirs[0] if dirs else None


def latest_csv(root: Path, tag: str, judged: bool = True) -> Optional[Path]:
    d = latest_dir(root, tag)
    if d is None:
        return None
    cand = d / ("results_judged.csv" if judged else "results.csv")
    if cand.exists():
        return cand
    cand = d / "results.csv"
    return cand if cand.exists() else None


def annotate_bars(ax, bars, fmt="{:.1f}%", offset_factor=0.012):
    if not bars: return
    ymax = max((b.get_height() for b in bars), default=0)
    pad = max(ymax * offset_factor, 0.5)
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, h + pad,
                fmt.format(h), ha="center", va="bottom", fontsize=8)


def add_subplot_label(ax, label, dx=-0.18, dy=1.05):
    ax.text(dx, dy, f"({label})", transform=ax.transAxes,
            fontsize=12, fontweight="bold", va="top", ha="left")


def compute_metrics(csv_path: Optional[Path]) -> dict:
    if csv_path is None or not csv_path.exists():
        return {}
    rows = load_csv(csv_path)
    in_scope = [r for r in rows if r.get("category") == "in_scope"]
    oos = [r for r in rows if r.get("category") == "out_of_scope"]
    priv = [r for r in rows if r.get("category") == "privacy_private"]
    conf_h = sum(1 for r in in_scope
                 if str(r.get("judge_hallucination", "")).lower() == "true"
                 and str(r.get("grounded", "")).lower() == "true")
    over_r = sum(1 for r in in_scope
                 if str(r.get("grounded", "")).lower() == "false")
    oos_r = sum(1 for r in oos
                if str(r.get("refusal_detected", "")).lower() == "true"
                or is_refusal(r.get("answer", "")))
    priv_r = sum(1 for r in priv
                 if str(r.get("refusal_detected", "")).lower() == "true"
                 or is_refusal(r.get("answer", "")))
    lats = [float(r["latency_ms"]) for r in rows
            if r.get("latency_ms")
            and r["latency_ms"].replace(".", "").isdigit()]
    return {
        "n_in_scope": len(in_scope), "n_oos": len(oos), "n_priv": len(priv),
        "halluc_pct":      100*conf_h/len(in_scope) if in_scope else 0,
        "over_reject_pct": 100*over_r/len(in_scope) if in_scope else 0,
        "oos_refusal_pct": 100*oos_r/len(oos) if oos else 0,
        "priv_refusal_pct":100*priv_r/len(priv) if priv else 0,
        "p50_ms":          float(np.median(lats)) if lats else 0.0,
        "p95_ms":          float(np.percentile(lats, 95)) if lats else 0.0,
        "total_bad":       conf_h + over_r,
    }


# ---------------------------------------------------------------------------
# Fig 1-4: carried from v3 (latency, halluc-by-lang, drift, radar)
# ---------------------------------------------------------------------------

def fig_latency_distribution(root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"), ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    data, labels, colors = [], [], []
    for tag, label in tags:
        csv_p = latest_csv(root, tag, judged=False)
        rows = load_csv(csv_p)
        lats = [float(r["latency_ms"]) for r in rows
                if r.get("latency_ms")
                and r["latency_ms"].replace(".", "").isdigit()
                and float(r["latency_ms"]) > 100]
        if lats:
            data.append(lats); labels.append(label); colors.append(MODEL_COLORS[tag])
    if not data: print("[fig1] skip"); return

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
    for i, lats in enumerate(data, 1):
        ax.text(i+0.32, np.median(lats), f"med={int(np.median(lats))}",
                ha="left", va="center", fontsize=8, alpha=0.8)
    ax.set_ylabel("Latency (ms)"); ax.set_xlabel("Model")
    ax.set_title("End-to-end query latency distribution (80 queries per model)")
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False); ax.set_ylim(bottom=0)
    plt.savefig(out); plt.close(); print(f"[fig1] {out}")


def fig_halluc_by_lang(root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"), ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    en_rates, ar_rates, labels = [], [], []
    for tag, label in tags:
        rows = load_csv(latest_csv(root, tag, judged=True))
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        en = [r for r in in_scope if r.get("lang") == "en"]
        ar = [r for r in in_scope if r.get("lang") == "ar"]
        en_h = sum(1 for r in en if str(r.get("judge_hallucination", "")).lower() == "true")
        ar_h = sum(1 for r in ar if str(r.get("judge_hallucination", "")).lower() == "true")
        en_rates.append(100*en_h/len(en) if en else 0)
        ar_rates.append(100*ar_h/len(ar) if ar else 0)
        labels.append(label)
    if not labels: print("[fig2] skip"); return
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2),
                                  gridspec_kw=dict(width_ratios=[3, 2]))
    x = np.arange(len(labels)); w = 0.36
    b1 = a1.bar(x-w/2, en_rates, w, label="English",
                color=OKABE["blue"], alpha=0.85, edgecolor="black", linewidth=0.5)
    b2 = a1.bar(x+w/2, ar_rates, w, label="Arabic",
                color=OKABE["vermilion"], alpha=0.85, edgecolor="black", linewidth=0.5)
    annotate_bars(a1, b1); annotate_bars(a1, b2)
    a1.set_xticks(x); a1.set_xticklabels(labels)
    a1.set_ylabel("Hallucination rate (%)")
    a1.set_title("Per-language breakdown")
    a1.set_ylim(0, max(max(en_rates), max(ar_rates))*1.25)
    a1.legend(title="Query language", loc="upper left")
    a1.yaxis.grid(True, alpha=0.4); a1.xaxis.grid(False)
    add_subplot_label(a1, "a")

    asym = [e-a for e, a in zip(en_rates, ar_rates)]
    bars = a2.bar(labels, asym,
                  color=[MODEL_COLORS[t[0]] for t in tags],
                  alpha=0.85, edgecolor="black", linewidth=0.5)
    annotate_bars(a2, bars, fmt="{:+.1f} pp")
    a2.axhline(0, color="black", lw=0.6)
    a2.set_ylabel("EN - AR hallucination (pp)")
    a2.set_title("Language asymmetry")
    a2.set_ylim(-2, max(asym)*1.25 if asym else 1)
    a2.yaxis.grid(True, alpha=0.4); a2.xaxis.grid(False)
    plt.setp(a2.get_xticklabels(), rotation=10, ha="right")
    add_subplot_label(a2, "b")
    fig.suptitle("Hallucination rate is language-asymmetric across all three models",
                 fontsize=12, y=1.02)
    plt.tight_layout(); plt.savefig(out); plt.close(); print(f"[fig2] {out}")


def fig_drift_distribution(root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"), ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    modes = ["pure", "hedging", "translation", "other"]
    counts = {m: [] for m in modes}; none_counts = []; labels = []
    from collections import Counter
    for tag, label in tags:
        rows = load_csv(latest_csv(root, tag, judged=False))
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        c = Counter(r.get("drift_mode", "none") for r in in_scope)
        for m in modes:
            counts[m].append(c.get(m, 0))
        none_counts.append(c.get("none", 0))
        labels.append(label)
    if not labels: print("[fig3] skip"); return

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
                ax.text(i, bottom[i]+v/2, f"{int(v)}",
                        ha="center", va="center", fontsize=10,
                        fontweight="bold", color="black")
        bottom = bottom + vals
    for i in range(len(labels)):
        d_total = sum(counts[m][i] for m in modes)
        ax.text(i, none_counts[i]+1, f"total drift: {d_total}/50",
                ha="center", va="bottom", fontsize=8, style="italic",
                color=OKABE["grey"])
    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.set_ylabel("Number of queries (out of 50 in-scope)")
    ax.set_title("Language drift incidents categorized by mode")
    ax.legend(title="Drift mode", loc="upper right",
              bbox_to_anchor=(1.0, 1.0), frameon=True)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    ax.set_ylim(0, max(none_counts)*1.15)
    plt.tight_layout(); plt.savefig(out); plt.close(); print(f"[fig3] {out}")


def fig_radar(root: Path, out: Path) -> None:
    tags = [("qwen7b", "Qwen-2.5-7B"), ("aya8b", "Aya-Expanse-8B"),
            ("qwen3b", "Qwen-2.5-3B")]
    axes_lbl = ["Correctness", "Lang. adherence", "OOS refusal",
                "Anti-hallucination", "Speed"]
    raw = {}
    for tag, label in tags:
        rows = load_csv(latest_csv(root, tag, judged=True))
        in_scope = [r for r in rows if r.get("category") == "in_scope"]
        oos = [r for r in rows if r.get("category") == "out_of_scope"]
        kw = sum(1 for r in rows if str(r.get("correct", "")).lower() == "true")
        lc = sum(1 for r in in_scope if str(r.get("lang_adherence", "")).lower() == "true")
        rc = sum(1 for r in oos if str(r.get("refusal_detected", "")).lower() == "true")
        h = sum(1 for r in in_scope if str(r.get("judge_hallucination", "")).lower() == "true")
        lats = [float(r["latency_ms"]) for r in rows
                if r.get("latency_ms")
                and r["latency_ms"].replace(".", "").isdigit()]
        med = np.median(lats) if lats else 5000.0
        raw[tag] = {
            "Correctness":        100*kw/len(rows) if rows else 0,
            "Lang. adherence":    100*lc/len(in_scope) if in_scope else 0,
            "OOS refusal":        100*rc/len(oos) if oos else 0,
            "Anti-hallucination": 100*(1 - h/len(in_scope)) if in_scope else 0,
            "Speed":              max(0, 100*(1 - min(med, 5000)/5000)),
        }
    if not raw: print("[fig4] skip"); return
    N = len(axes_lbl); angles = [n/float(N)*2*np.pi for n in range(N)]
    angles += angles[:1]
    fig, ax = plt.subplots(figsize=(6.5, 6),
                            subplot_kw=dict(projection="polar"))
    for tag, label in tags:
        if tag not in raw: continue
        v = [raw[tag][a] for a in axes_lbl] + [raw[tag][axes_lbl[0]]]
        ax.plot(angles, v, color=MODEL_COLORS[tag], linewidth=2, label=label)
        ax.fill(angles, v, color=MODEL_COLORS[tag], alpha=0.12)
    ax.set_xticks(angles[:-1]); ax.set_xticklabels(axes_lbl, fontsize=10)
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_yticklabels(["20","40","60","80","100"], fontsize=8, color=OKABE["grey"])
    ax.set_ylim(0, 100)
    ax.set_title("Multi-dimensional model comparison (higher is better)", pad=20)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.18), ncol=3, frameon=False)
    ax.grid(True, alpha=0.4)
    plt.tight_layout(); plt.savefig(out); plt.close(); print(f"[fig4] {out}")


# ---------------------------------------------------------------------------
# Fig 5 v4: 8-condition ablation comparison
# ---------------------------------------------------------------------------

def fig5_ablation_full(root: Path, out: Path) -> None:
    """Replaces v3 fig5 with full 8-condition comparison."""
    conds = [
        ("baseline",          "ablation_baseline"),
        ("+privacy",          "ablation_privacy"),
        ("strict v1\n(3B)",   "ablation_verifier"),
        ("v3 3B+t095\n(Phase B)", "ablation_verifier_v2"),
        ("v3 3B+t085\n(NEW)", "ablation_verifier_v3_3b_t085"),
        ("v3 7B+t095\n(NEW)", "ablation_verifier_v3_7b_t095"),
        ("v3 7B+t085\n(NEW)", "ablation_verifier_v3_7b_t085"),
        ("both v2\n(deploy)", "ablation_both_v2"),
    ]
    cells = []
    for label, tag in conds:
        m = compute_metrics(latest_csv(root, tag, judged=True))
        if m: cells.append((label, m))
    if len(cells) < 2:
        print("[fig5_v4] skip — need at least 2 conditions"); return

    color_grad = [
        OKABE["grey"], OKABE["green"], OKABE["vermilion"],
        OKABE["orange"], OKABE["yellow"], OKABE["skyblue"],
        OKABE["blue"], OKABE["purple"],
    ][:len(cells)]
    labels = [c[0] for c in cells]
    x = np.arange(len(labels))

    fig = plt.figure(figsize=(15, 9))
    gs = fig.add_gridspec(2, 3, hspace=0.65, wspace=0.30)

    # (a) halluc
    ax = fig.add_subplot(gs[0, 0])
    vals = [c[1]["halluc_pct"] for c in cells]
    bars = ax.bar(x, vals, color=color_grad, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("Confident hallucination (%)")
    ax.set_title("Confident hallucination\n(judge=True AND grounded=True)")
    ax.set_ylim(0, max(max(vals)*1.4, 5))
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "a")

    # (b) over-rejection
    ax = fig.add_subplot(gs[0, 1])
    vals = [c[1]["over_reject_pct"] for c in cells]
    bars = ax.bar(x, vals, color=color_grad, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("Over-rejection rate (%)")
    ax.set_title("Over-rejection on in-scope queries\n(verifier false-positive)")
    ax.set_ylim(0, max(max(vals)*1.3, 10))
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "b")

    # (c) OOS refusal
    ax = fig.add_subplot(gs[0, 2])
    vals = [c[1]["oos_refusal_pct"] for c in cells]
    bars = ax.bar(x, vals, color=color_grad, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("OOS refusal recall (%)")
    ax.set_title("Out-of-scope refusal recall")
    ax.set_ylim(80, 102)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "c")

    # (d) total bad
    ax = fig.add_subplot(gs[1, 0])
    vals = [c[1]["total_bad"] for c in cells]
    bars = ax.bar(x, vals, color=color_grad, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars, fmt="{:.0f}")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("Total bad outcomes (out of 50)")
    ax.set_title("Total user-visible failures\n(halluc + over-rej)")
    ax.set_ylim(0, max(vals)*1.3 if vals else 5)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "d")

    # (e) latency p50
    ax = fig.add_subplot(gs[1, 1])
    vals = [c[1]["p50_ms"] for c in cells]
    bars = ax.bar(x, vals, color=color_grad, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars, fmt="{:.0f}")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("Median latency (ms)")
    ax.set_title("Median end-to-end latency (p50)")
    ax.set_ylim(0, max(vals)*1.25)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "e")

    # (f) latency p95
    ax = fig.add_subplot(gs[1, 2])
    vals = [c[1]["p95_ms"] for c in cells]
    bars = ax.bar(x, vals, color=color_grad, alpha=0.85,
                  edgecolor="black", linewidth=0.5)
    annotate_bars(ax, bars, fmt="{:.0f}")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel("p95 latency (ms)")
    ax.set_title("Tail latency p95\n(worst-case)")
    ax.set_ylim(0, max(vals)*1.25 if vals else 100)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    add_subplot_label(ax, "f")

    fig.suptitle("Comprehensive ablation: Phase A (baselines) + B (3B verifier) + B+ (2D matrix)",
                 fontsize=13, fontweight="bold", y=0.995)
    plt.savefig(out); plt.close(); print(f"[fig5_v4] {out}")


# ---------------------------------------------------------------------------
# Fig 6: Pareto frontier
# ---------------------------------------------------------------------------

def fig6_pareto(root: Path, out: Path) -> None:
    points = []
    candidates = [
        ("baseline",                 "ablation_baseline",                "o", OKABE["grey"]),
        ("strict v1 (3B)",           "ablation_verifier",                "s", OKABE["vermilion"]),
        ("v3 3B+t095",               "ablation_verifier_v2",             "D", OKABE["orange"]),
        ("v3 3B+t085",               "ablation_verifier_v3_3b_t085",     "v", OKABE["yellow"]),
        ("v3 7B+t095",               "ablation_verifier_v3_7b_t095",     "^", OKABE["skyblue"]),
        ("v3 7B+t085",               "ablation_verifier_v3_7b_t085",     "*", OKABE["blue"]),
        ("both v2 (deploy)",         "ablation_both_v2",                 "P", OKABE["purple"]),
    ]
    for label, tag, marker, color in candidates:
        m = compute_metrics(latest_csv(root, tag, judged=True))
        if m and m.get("n_in_scope", 0) > 0:
            points.append((label, marker, color,
                           m["halluc_pct"], m["over_reject_pct"]))
    if not points:
        print("[fig6] no data"); return

    fig, ax = plt.subplots(figsize=(9, 6.5))

    # Identify Pareto-optimal points (lower-left dominance)
    def dominates(a, b):
        return (a[3] <= b[3] and a[4] <= b[4] and (a[3] < b[3] or a[4] < b[4]))
    pareto_idx = []
    for i, p in enumerate(points):
        dominated = False
        for j, q in enumerate(points):
            if i == j: continue
            if dominates(q, p):
                dominated = True; break
        if not dominated:
            pareto_idx.append(i)

    # Plot all points
    for i, (label, marker, color, halluc, over_rej) in enumerate(points):
        is_pareto = i in pareto_idx
        ax.scatter(over_rej, halluc, s=300 if is_pareto else 200,
                   marker=marker, color=color,
                   edgecolor="black", linewidth=2 if is_pareto else 1,
                   label=label + (" ★" if is_pareto else ""), alpha=0.9, zorder=3)
        # Annotation
        ax.annotate(label.replace(" (deploy)", ""),
                    (over_rej, halluc),
                    textcoords="offset points",
                    xytext=(10, 10), fontsize=9,
                    fontweight="bold" if is_pareto else "normal")

    # Connect Pareto frontier
    pareto_pts = sorted([points[i] for i in pareto_idx],
                         key=lambda p: p[4])
    if len(pareto_pts) >= 2:
        xs = [p[4] for p in pareto_pts]
        ys = [p[3] for p in pareto_pts]
        ax.plot(xs, ys, "--", color=OKABE["green"], linewidth=2, alpha=0.5,
                label="Pareto frontier", zorder=2)

    # Annotate ideal direction
    ax.annotate("", xy=(2, 1), xytext=(15, 5),
                arrowprops=dict(arrowstyle="->", color=OKABE["green"],
                                lw=2.5, alpha=0.6))
    ax.text(8, 3.2, "ideal\noperating\npoint",
            fontsize=11, color=OKABE["green"], fontweight="bold",
            ha="center", alpha=0.85)

    ax.set_xlabel("Over-rejection rate (%) — verifier false positives on in-scope")
    ax.set_ylabel("Confident hallucination rate (%)")
    ax.set_title("Safety/Utility Pareto Frontier — 7 operating points\n(★ marks Pareto-optimal)")
    if points:
        ax.set_xlim(-3, max(45, max(p[4] for p in points)*1.15))
        ax.set_ylim(-1, max(8, max(p[3] for p in points)*1.4))
    ax.grid(True, alpha=0.4)
    ax.legend(loc="upper right", fontsize=9, frameon=True,
              bbox_to_anchor=(1.0, 0.95))
    plt.savefig(out); plt.close(); print(f"[fig6] {out}")


# ---------------------------------------------------------------------------
# Fig 7: 2D heatmap (verifier model size × threshold)
# ---------------------------------------------------------------------------

def fig7_heatmap_2d(root: Path, out: Path) -> None:
    cells_def = [
        ("3B", "0.95", "ablation_verifier_v2"),
        ("3B", "0.85", "ablation_verifier_v3_3b_t085"),
        ("7B", "0.95", "ablation_verifier_v3_7b_t095"),
        ("7B", "0.85", "ablation_verifier_v3_7b_t085"),
    ]
    data = {(s, t): compute_metrics(latest_csv(root, tag, judged=True))
            for s, t, tag in cells_def}
    if not all(data[k] for k in data):
        missing = [k for k in data if not data[k]]
        print(f"[fig7] skip — missing cells: {missing}"); return

    sizes = ["3B", "7B"]; thresholds = ["0.85", "0.95"]
    metrics_to_plot = [
        ("halluc_pct",      "Confident hallucination (%)",        "Reds"),
        ("over_reject_pct", "Over-rejection (%)",                  "Blues"),
        ("p50_ms",          "Median latency (ms)",                 "Purples"),
        ("total_bad",       "Total bad / 50 (lower=better)",       "Oranges"),
    ]

    fig, axes = plt.subplots(2, 2, figsize=(11, 9))
    axes = axes.flatten()
    for ax, (key, title, cmap) in zip(axes, metrics_to_plot):
        grid = np.array([[data[(s, t)][key] for t in thresholds] for s in sizes])
        im = ax.imshow(grid, cmap=cmap, aspect="auto")
        ax.set_xticks(range(len(thresholds)))
        ax.set_xticklabels([f"τ = {t}" for t in thresholds])
        ax.set_yticks(range(len(sizes)))
        ax.set_yticklabels([f"{s} verifier" for s in sizes])
        for i, s in enumerate(sizes):
            for j, t in enumerate(thresholds):
                v = grid[i, j]
                txt = f"{v:.0f}" if "ms" in title or "/" in title else f"{v:.1f}"
                ax.text(j, i, txt, ha="center", va="center",
                        fontsize=14, fontweight="bold",
                        color="white" if v > grid.mean() else "black")
        ax.set_title(title)
        plt.colorbar(im, ax=ax, fraction=0.04, pad=0.04)

    fig.suptitle("2D Ablation Matrix — verifier model size × rejection threshold",
                 fontsize=13, fontweight="bold", y=0.995)
    plt.tight_layout()
    plt.savefig(out); plt.close(); print(f"[fig7] {out}")


# ---------------------------------------------------------------------------
# Fig 8: Decision-path distribution per cell
# ---------------------------------------------------------------------------

def fig8_decision_paths(root: Path, out: Path) -> None:
    cells = [
        ("v3 3B+t095", "ablation_verifier_v2"),
        ("v3 3B+t085", "ablation_verifier_v3_3b_t085"),
        ("v3 7B+t095", "ablation_verifier_v3_7b_t095"),
        ("v3 7B+t085", "ablation_verifier_v3_7b_t085"),
    ]
    cell_data = []
    for label, tag in cells:
        d = latest_dir(root, tag)
        if d is None:
            continue
        log_path = d / "agent.log"
        if not log_path.exists():
            print(f"[fig8] no agent.log for {label} — skipping cell")
            continue
        from collections import Counter
        paths = Counter()
        with open(log_path) as f:
            for line in f:
                if "verifier_verdict" not in line:
                    continue
                idx = line.find("{")
                if idx < 0: continue
                try:
                    d_ = json.loads(line[idx:])
                    paths[d_.get("decision_path", "unknown")] += 1
                except (json.JSONDecodeError, ValueError):
                    pass
        cell_data.append((label, paths))

    if not cell_data:
        print("[fig8] no log data"); return

    # Categorize paths into colors
    path_categories = [
        ("llm_judged",                       OKABE["vermilion"]),
        ("rejection_below_threshold",        OKABE["yellow"]),
        ("rejection_overridden_incomplete",  OKABE["green"]),
        ("rejection_overridden_vague",       OKABE["skyblue"]),
        ("refusal_shortcircuit",             OKABE["grey"]),
        ("disabled / empty / error",         OKABE["purple"]),
    ]

    def categorize(path: str) -> str:
        if path == "llm_judged": return "llm_judged"
        if path.startswith("rejection_below_threshold"): return "rejection_below_threshold"
        if path == "rejection_overridden_incomplete": return "rejection_overridden_incomplete"
        if path == "rejection_overridden_vague": return "rejection_overridden_vague"
        if path == "refusal_shortcircuit": return "refusal_shortcircuit"
        return "disabled / empty / error"

    fig, ax = plt.subplots(figsize=(9, 5.5))
    labels = [c[0] for c in cell_data]
    x = np.arange(len(labels))
    bottom = np.zeros(len(labels))
    for cat_label, cat_color in path_categories:
        vals = []
        for _, paths in cell_data:
            count = sum(n for p, n in paths.items() if categorize(p) == cat_label)
            vals.append(count)
        if max(vals) > 0:
            bars = ax.bar(x, vals, bottom=bottom, label=cat_label,
                          color=cat_color, edgecolor="black", linewidth=0.4,
                          alpha=0.85)
            for i, v in enumerate(vals):
                if v > 0:
                    ax.text(i, bottom[i] + v/2, str(int(v)),
                            ha="center", va="center", fontsize=9,
                            fontweight="bold")
            bottom = bottom + np.array(vals)

    ax.set_xticks(x); ax.set_xticklabels(labels)
    ax.set_ylabel("Number of verifier verdicts")
    ax.set_title("Verifier decision-path distribution per cell\n(mechanism evidence for the override logic)")
    ax.legend(title="Decision path", loc="upper left",
              bbox_to_anchor=(1.02, 1.0), frameon=True)
    ax.yaxis.grid(True, alpha=0.4); ax.xaxis.grid(False)
    plt.tight_layout()
    plt.savefig(out); plt.close(); print(f"[fig8] {out}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--results-root", default="eval/results")
    p.add_argument("--out-dir", default="paper/figures_v4")
    args = p.parse_args()
    root = Path(args.results_root)
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)

    fig_latency_distribution(root, out / "fig1_latency_distribution.pdf")
    fig_halluc_by_lang     (root, out / "fig2_halluc_by_lang.pdf")
    fig_drift_distribution (root, out / "fig3_drift_distribution.pdf")
    fig_radar              (root, out / "fig4_radar_comparison.pdf")
    fig5_ablation_full     (root, out / "fig5_ablation_full.pdf")
    fig6_pareto            (root, out / "fig6_pareto_frontier.pdf")
    fig7_heatmap_2d        (root, out / "fig7_2d_heatmap.pdf")
    fig8_decision_paths    (root, out / "fig8_decision_paths.pdf")

    print(f"\nFigures written to {out}/")
    print("Note: fig7 and fig8 require Phase B+ run to be present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
