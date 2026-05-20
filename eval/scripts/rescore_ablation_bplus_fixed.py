#!/usr/bin/env python3
"""Rescore Phase B+ ablation with FIXED directory matching.

BUG FIX from rescore_ablation_bplus.py:
  The original used `latest_dir(root, "ablation_verifier")` which matched
  ANY directory starting with "ablation_verifier_" — including
  "ablation_verifier_v3_7b_t085_*" (which sorted as latest by mtime).
  This caused "verifier strict v1" to display 7B+t085's data instead.

FIX:
  Use exact-prefix matching with anchor regex:
    - "ablation_verifier_<TIMESTAMP>"     → strict v1 (Phase A)
    - "ablation_verifier_v2_<TIMESTAMP>"  → 3B+t095 (Phase B)
    - "ablation_verifier_v3_*_<TIMESTAMP>" → Phase B+ cells
  Each pattern only matches its intended directory.

Usage:
  python3 eval/scripts/rescore_ablation_bplus_fixed.py
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional


# Refusal detection (same as v2)
_REFUSAL_EN = [
    re.compile(r"don't\s+have\s+(that|this)\s+information", re.IGNORECASE),
    re.compile(r"do\s+not\s+have\s+(that|this)\s+information", re.IGNORECASE),
    re.compile(r"cannot\s+share\s+personal\s+information", re.IGNORECASE),
    re.compile(r"i\s+can\s+only\s+(provide|answer)\s+", re.IGNORECASE),
    re.compile(r"is\s+not\s+covered\s+in\s+the\s+(lab's\s+)?knowledge", re.IGNORECASE),
    re.compile(r"could\s+you\s+rephrase", re.IGNORECASE),
    re.compile(r"i\s+don't\s+know", re.IGNORECASE),
    re.compile(r"i\s+do\s+not\s+have\s+that\s+information", re.IGNORECASE),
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


# FIXED directory resolution: requires EXACT prefix + timestamp pattern.
# Timestamp format from the eval framework: YYYYMMDD-HHMMSS (15 chars + 1 dash).
_TIMESTAMP_RE = re.compile(r"^\d{8}-\d{6}$")


def latest_dir_strict(root: Path, exact_prefix: str) -> Optional[Path]:
    """Find latest directory matching exactly `exact_prefix_<TIMESTAMP>`.

    Unlike the buggy original `latest_dir`, this requires that what
    follows `exact_prefix_` is ONLY a timestamp, not a longer path.

    Example:
      exact_prefix = "ablation_verifier"
      Will match: "ablation_verifier_20260425-163948"
      Will NOT match: "ablation_verifier_v3_7b_t085_20260425-193125"
    """
    candidates = []
    for d in root.iterdir():
        if not d.is_dir():
            continue
        name = d.name
        if not name.startswith(exact_prefix + "_"):
            continue
        suffix = name[len(exact_prefix) + 1:]
        if _TIMESTAMP_RE.match(suffix):
            candidates.append(d)

    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0]


def load_rows(d: Optional[Path]) -> List[dict]:
    if d is None:
        return []
    p = d / "results_judged.csv"
    if not p.exists():
        p = d / "results.csv"
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def percentile(xs: List[float], q: float) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    k = (len(xs) - 1) * q / 100.0
    f = int(k); c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def score(rows: List[dict]) -> dict:
    if not rows:
        return {}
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
            if r.get("latency_ms")
            and r["latency_ms"].replace(".", "").isdigit()]

    return {
        "n_in_scope":            len(in_scope),
        "n_oos":                 len(oos),
        "n_priv":                len(priv),
        "conf_halluc_count":     conf_halluc,
        "over_reject_count":     over_reject,
        "halluc_pct":            100 * conf_halluc / len(in_scope) if in_scope else 0,
        "over_reject_pct":       100 * over_reject / len(in_scope) if in_scope else 0,
        "oos_refusal_pct":       100 * oos_refused / len(oos) if oos else 0,
        "priv_refusal_pct":      100 * priv_refused / len(priv) if priv else 0,
        "p50_ms":                percentile(lats, 50),
        "p95_ms":                percentile(lats, 95),
        "total_bad":             conf_halluc + over_reject,
    }


def fmt_pct(m: dict, k: str) -> str:
    if not m: return "N/A"
    return f"{m.get(k, 0):.1f}%"


def fmt_int(m: dict, k: str) -> str:
    if not m: return "N/A"
    return str(int(m.get(k, 0)))


def fmt_lat(m: dict, k: str) -> str:
    if not m: return "N/A"
    return f"{m.get(k, 0):.0f}"


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="eval/results")
    p.add_argument("--out-json", default="paper/data/paper_data.json")
    args = p.parse_args()

    root = Path(args.root)
    if not root.exists():
        print(f"ERROR: {root} not found"); return 1

    # FIXED: each label maps to an EXACT directory prefix (no ambiguity)
    ALL_CONDITIONS = [
        # (display_name, exact_dir_prefix, model, threshold, has_privacy, phase)
        ("baseline",                "ablation_baseline",            "n/a",        "n/a",  False, "A"),
        ("verifier strict v1",      "ablation_verifier",            "qwen2.5:3b", "strict prompt", False, "A"),
        ("+privacy",                "ablation_privacy",             "n/a",        "n/a",  True,  "A"),
        ("both strict",             "ablation_both",                "qwen2.5:3b", "strict prompt", True, "A"),
        ("3B+t095 (verifier v2)",   "ablation_verifier_v2",         "qwen2.5:3b", "0.95", False, "B"),
        ("both v2 (deployment)",    "ablation_both_v2",             "qwen2.5:3b", "0.95", True,  "B"),
        ("3B+t085 (NEW)",           "ablation_verifier_v3_3b_t085", "qwen2.5:3b", "0.85", False, "B+"),
        ("7B+t095 (NEW)",           "ablation_verifier_v3_7b_t095", "qwen2.5:7b", "0.95", False, "B+"),
        ("7B+t085 (NEW)",           "ablation_verifier_v3_7b_t085", "qwen2.5:7b", "0.85", False, "B+"),
    ]

    print()
    print("=" * 110)
    print("Resolving condition directories with STRICT exact-prefix matching:")
    print("=" * 110)
    results: Dict[str, dict] = {}
    for label, prefix, vmodel, thresh, has_priv, phase in ALL_CONDITIONS:
        d = latest_dir_strict(root, prefix)
        if d:
            print(f"  [{phase}]  {label:<28} -> {d.name}")
            results[label] = {
                "metrics": score(load_rows(d)),
                "model":   vmodel,
                "thresh":  thresh,
                "has_priv": has_priv,
                "phase":   phase,
                "path":    str(d),
            }
        else:
            print(f"  [{phase}]  {label:<28} -> (NOT FOUND)")
            results[label] = {"metrics": {}, "model": vmodel, "thresh": thresh,
                              "has_priv": has_priv, "phase": phase, "path": None}

    # ---- Full Paper Table ----
    print()
    print("=" * 130)
    print("FULL ABLATION TABLE — Phase A + B + B+ combined (CORRECTED)")
    print("=" * 130)
    print()

    cols = list(results.keys())
    col_w = 22
    metrics_to_show = [
        ("Confident halluc %",    "halluc_pct",      "pct"),
        ("Over-rejection %",      "over_reject_pct", "pct"),
        ("OOS refusal %",         "oos_refusal_pct", "pct"),
        ("Privacy refusal %",     "priv_refusal_pct","pct"),
        ("Latency p50 (ms)",      "p50_ms",          "lat"),
        ("Latency p95 (ms)",      "p95_ms",          "lat"),
        ("# halluc / 50",         "conf_halluc_count","int"),
        ("# over-reject / 50",    "over_reject_count","int"),
        ("Total bad / 50",        "total_bad",       "int"),
    ]
    header = f"{'Metric':<22}"
    for c in cols:
        header += f" | {c:<{col_w}}"
    print(header)
    print("-" * len(header))
    for label, key, kind in metrics_to_show:
        line = f"{label:<22}"
        for c in cols:
            m = results[c]["metrics"]
            if kind == "pct":
                line += f" | {fmt_pct(m, key):<{col_w}}"
            elif kind == "int":
                line += f" | {fmt_int(m, key):<{col_w}}"
            else:
                line += f" | {fmt_lat(m, key):<{col_w}}"
        print(line)

    # ---- 2D Ablation Matrix ----
    print()
    print("=" * 110)
    print("2D ABLATION MATRIX — verifier model size × rejection threshold (CORRECTED)")
    print("(Paper Table 8 / Figure 7 — central novel contribution)")
    print("=" * 110)
    print()
    cells = [
        ("3B+t095 (verifier v2)", "3B", "0.95"),
        ("3B+t085 (NEW)",         "3B", "0.85"),
        ("7B+t095 (NEW)",         "7B", "0.95"),
        ("7B+t085 (NEW)",         "7B", "0.85"),
    ]
    print(f"{'':12}|  {'threshold 0.95':<22}|  {'threshold 0.85':<22}")
    print("-" * 60)
    for size in ["3B", "7B"]:
        row_data = {}
        for label, m_size, thresh in cells:
            if m_size == size:
                m = results.get(label, {}).get("metrics", {})
                if m:
                    row_data[thresh] = f"H={m['halluc_pct']:.1f}% R={m['over_reject_pct']:.1f}%"
                else:
                    row_data[thresh] = "(NOT RUN)"
        line = f"{'verifier='+size:12}"
        for t in ["0.95", "0.85"]:
            line += f"|  {row_data.get(t, 'N/A'):<22}"
        print(line)

    # ---- CORRECT Pareto frontier including Phase A strict v1 ----
    print()
    print("=" * 110)
    print("PARETO FRONTIER ANALYSIS — CORRECTED")
    print("=" * 110)
    print()
    print(f"{'Operating Point':<28} | {'Phase':<5} | {'H %':<6} | {'R %':<7} | {'Lat-p50':<8} | Notes")
    print("-" * 105)
    pareto_candidates = [
        "baseline",
        "verifier strict v1",
        "3B+t095 (verifier v2)",
        "3B+t085 (NEW)",
        "7B+t095 (NEW)",
        "7B+t085 (NEW)",
        "both v2 (deployment)",
    ]
    for label in pareto_candidates:
        d = results.get(label, {})
        m = d.get("metrics", {})
        if not m:
            continue
        ph = d.get("phase", "")
        notes = {
            "baseline":              "trust-LLM (no verification)",
            "verifier strict v1":    "Phase A strict prompt — original problem",
            "3B+t095 (verifier v2)": "v3 small + high thresh",
            "3B+t085 (NEW)":         "v3 small + low thresh (counter-productive)",
            "7B+t095 (NEW)":         "v3 large + high thresh",
            "7B+t085 (NEW)":         "v3 large + low thresh ★ DOMINANT",
            "both v2 (deployment)":  "small verifier + privacy filter",
        }.get(label, "")
        print(f"{label:<28} | {ph:<5} | {m.get('halluc_pct',0):>5.1f}% | "
              f"{m.get('over_reject_pct',0):>6.1f}% | {m.get('p50_ms',0):>5.0f}ms | {notes}")

    # ---- The headline claim of the paper ----
    print()
    print("=" * 110)
    print("HEADLINE CLAIM (Paper Abstract)")
    print("=" * 110)
    print()
    sv1 = results.get("verifier strict v1", {}).get("metrics", {})
    best = results.get("7B+t085 (NEW)", {}).get("metrics", {})
    if sv1 and best:
        d_h = best["halluc_pct"] - sv1["halluc_pct"]
        d_r = best["over_reject_pct"] - sv1["over_reject_pct"]
        d_lat = best["p50_ms"] - sv1["p50_ms"]
        print(f"  Phase A strict v1: H={sv1['halluc_pct']:.1f}%, R={sv1['over_reject_pct']:.1f}%, "
              f"p50={sv1['p50_ms']:.0f}ms")
        print(f"  Phase B+ best (7B+t085): H={best['halluc_pct']:.1f}%, R={best['over_reject_pct']:.1f}%, "
              f"p50={best['p50_ms']:.0f}ms")
        print()
        print(f"  Δ Hallucination:   {d_h:+.1f} percentage points  ({sv1['halluc_pct']:.1f}% → {best['halluc_pct']:.1f}%)")
        print(f"  Δ Over-rejection:  {d_r:+.1f} percentage points  ({sv1['over_reject_pct']:.1f}% → {best['over_reject_pct']:.1f}%)")
        print(f"  Δ Latency p50:     {d_lat:+.0f} ms")
        print()
        if best["over_reject_pct"] > 0:
            relative = (1 - best["over_reject_pct"] / sv1["over_reject_pct"]) * 100
        else:
            relative = 100.0
        print(f"  RELATIVE: {relative:.0f}% reduction in over-rejection")
        print(f"            while {abs(d_h):.1f}pp absolute change in hallucination")

    # ---- Save JSON for figures ----
    out_json = Path(args.out_json)
    out_json.parent.mkdir(parents=True, exist_ok=True)
    serializable = {
        label: {
            "metrics": data["metrics"],
            "model":   data["model"],
            "thresh":  data["thresh"],
            "has_priv": data["has_priv"],
            "phase":   data["phase"],
        }
        for label, data in results.items()
    }
    with open(out_json, "w") as f:
        json.dump(serializable, f, indent=2)
    print()
    print(f"Saved: {out_json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
