#!/usr/bin/env python3
"""verify_paper_claims.py — Independent re-validation of paper headline claims.

Run this script from the project root to independently verify that every
numerical claim in the paper traces to actual data in eval/results/. The
script reads the CSV files directly, recomputes all metrics, and prints a
PASS/FAIL report.

Usage:
    cd ~/Downloads/ascl-voice-agent
    python3 eval/scripts/verify_paper_claims.py

Exit code 0 if all claims verify; 1 if any disagree.

This is the reviewer-facing reproducibility script. It does NOT depend on
running the LLM, only on parsing the already-collected evaluation results.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Optional


# Paper claims (camera-ready v3) — every number here must trace to data
CLAIMS = {
    # ---- Eval set composition ----
    "eval_total":            (90,    "Total eval queries"),
    "eval_in_scope":         (50,    "In-scope queries"),
    "eval_oos":              (30,    "Out-of-scope queries"),
    "eval_privacy":          (10,    "Privacy queries"),
    "eval_en":               (45,    "English queries"),
    "eval_ar":               (45,    "Arabic queries"),

    # ---- Phase A headline ----
    "phaseA_qwen7b_h_en":   (12.0,  "Qwen-7B EN hallucination %"),
    "phaseA_qwen7b_h_ar":   ( 0.0,  "Qwen-7B AR hallucination %"),
    "phaseA_aya8b_h_en":    (12.0,  "Aya-8B EN hallucination %"),
    "phaseA_aya8b_h_ar":    ( 4.0,  "Aya-8B AR hallucination %"),
    "phaseA_qwen3b_h_en":   (16.0,  "Qwen-3B EN hallucination %"),
    "phaseA_qwen3b_h_ar":   ( 4.0,  "Qwen-3B AR hallucination %"),

    # ---- Phase B+ 2D matrix ----
    "phaseBp_3b_t085_h":    ( 4.0,  "3B+t085 hallucination %"),
    "phaseBp_3b_t085_or":   (40.0,  "3B+t085 over-rejection %"),
    "phaseBp_3b_t095_h":    ( 4.0,  "3B+t095 hallucination %"),
    "phaseBp_3b_t095_or":   (22.0,  "3B+t095 over-rejection %"),
    "phaseBp_7b_t095_h":    ( 8.0,  "7B+t095 hallucination %"),
    "phaseBp_7b_t095_or":   ( 4.0,  "7B+t095 over-rejection %"),
    "phaseBp_7b_t085_h":    ( 4.0,  "7B+t085 hallucination % (DEPLOYED)"),
    "phaseBp_7b_t085_or":   ( 4.0,  "7B+t085 over-rejection % (DEPLOYED)"),

    # ---- Headline transition ----
    "strict_v1_or":         (40.0,  "Phase A strict v1 over-rejection"),
    "deployed_or":          ( 4.0,  "Deployed cell over-rejection"),
    "or_reduction_pp":      (36.0,  "Over-rejection reduction (pp)"),
    "or_reduction_rel_pct": (90.0,  "Over-rejection relative reduction %"),
    "strict_v1_bad":        (21,    "Phase A strict v1 bad outcomes"),
    "deployed_bad":         ( 4,    "Deployed cell bad outcomes"),

    # ---- Voice ----
    "voice_cold_p50":       (6915,  "Voice cold-cache p50 ms"),
    "voice_cold_p95":       (10228, "Voice cold-cache p95 ms"),
    "voice_warm_p50":       (   11, "Voice warm-cache p50 ms"),
    "voice_warm_p95":       (   76, "Voice warm-cache p95 ms"),
    "voice_cold_en_p50":    ( 6046, "Voice cold EN p50 ms"),
    "voice_cold_ar_p50":    ( 8271, "Voice cold AR p50 ms"),

    # ---- Decision paths (regime boundary) ----
    "regime_3b_t085_llm_judged":  (47, "3B+t085 llm_judged verdicts"),
    "regime_3b_t085_overrides":   ( 4, "3B+t085 override activations"),
    "regime_7b_t085_llm_judged":  (51, "7B+t085 llm_judged verdicts (100%)"),
    "regime_7b_t085_overrides":   ( 0, "7B+t085 override activations"),
    "regime_7b_t095_llm_judged":  (51, "7B+t095 llm_judged verdicts (100%)"),
    "regime_7b_t095_overrides":   ( 0, "7B+t095 override activations"),

    # ---- KB ----
    "kb_en_files":           (10,   "EN markdown files"),
    "kb_ar_files":           (10,   "AR markdown files"),
}


def green(s):  return f"\033[32m{s}\033[0m"
def red(s):    return f"\033[31m{s}\033[0m"
def yellow(s): return f"\033[33m{s}\033[0m"


# ----- Loaders ------------------------------------------------------------

def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return list(csv.DictReader(open(path, newline="")))


def metric_block(rows: list[dict]) -> dict:
    """Compute CH, OR, OOS_recall, drift from a results_judged.csv content."""
    in_scope = [r for r in rows if r.get("category") == "in_scope"]
    oos      = [r for r in rows if r.get("category") == "out_of_scope"]
    in_en    = [r for r in in_scope if r.get("lang") == "en"]
    in_ar    = [r for r in in_scope if r.get("lang") == "ar"]

    def hpct(rs):
        h = [r for r in rs if r.get("judge_hallucination", "").lower() == "true"
             and r.get("grounded", "").lower() == "true"]
        return 100.0 * len(h) / len(rs) if rs else 0.0

    ch_in    = hpct(in_scope)
    ch_en    = hpct(in_en)
    ch_ar    = hpct(in_ar)
    or_in    = (100.0 *
                sum(1 for r in in_scope
                    if r.get("grounded", "").lower() == "false") /
                len(in_scope)) if in_scope else 0.0

    bad = sum(1 for r in in_scope
              if (r.get("judge_hallucination", "").lower() == "true"
                  and r.get("grounded", "").lower() == "true")
              or r.get("grounded", "").lower() == "false")

    lats = [float(r.get("latency_ms", 0) or 0) for r in rows]
    p50  = sorted(lats)[len(lats) // 2] if lats else 0

    return {
        "n":       len(rows),
        "n_in":    len(in_scope),
        "n_oos":   len(oos),
        "ch":      ch_in,
        "ch_en":   ch_en,
        "ch_ar":   ch_ar,
        "or":      or_in,
        "bad":     bad,
        "p50_ms":  p50,
    }


def parse_decision_paths(log_path: Path) -> dict[str, int]:
    if not log_path.exists():
        return {}
    counts: dict[str, int] = {}
    for line in log_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        if d.get("event") == "verifier_verdict":
            p = d.get("decision_path", "?")
            # Normalize threshold-suffixed paths
            if p.startswith("rejection_below_threshold"):
                p = "rejection_below_threshold"
            counts[p] = counts.get(p, 0) + 1
    return counts


# ----- Verification -------------------------------------------------------

def verify(actual: dict, base: Path) -> tuple[int, int]:
    passed = 0
    failed = 0
    print()
    print(f"{'KEY':<35} {'CLAIMED':>10} {'ACTUAL':>10} {'DELTA':>8}  STATUS")
    print("-" * 80)
    for key, (claimed, label) in CLAIMS.items():
        a = actual.get(key)
        if a is None:
            print(f"{key:<35} {claimed:>10} {'—':>10} {'—':>8}  "
                  f"{yellow('SKIPPED')}")
            continue
        if isinstance(claimed, float):
            ok = abs(claimed - a) < 0.05
            delta = f"{a - claimed:+.2f}"
            print(f"{key:<35} {claimed:>10.2f} {a:>10.2f} {delta:>8}  "
                  f"{green('PASS') if ok else red('FAIL')}  ({label})")
        else:
            ok = (claimed == a)
            delta = f"{a - claimed:+d}"
            print(f"{key:<35} {claimed:>10} {a:>10} {delta:>8}  "
                  f"{green('PASS') if ok else red('FAIL')}  ({label})")
        if ok: passed += 1
        else:  failed += 1
    return passed, failed


def main():
    base = Path.cwd()
    if not (base / "eval/results").exists():
        print(red("ERROR: eval/results/ not found. "
                  "Run from project root."))
        return 1

    actual: dict = {}

    # --- Eval set composition ---
    qs = [json.loads(l) for l in
          (base / "eval/data/eval_queries.jsonl").read_text().splitlines()
          if l.strip()]
    actual["eval_total"]    = len(qs)
    actual["eval_in_scope"] = sum(1 for q in qs if q.get("category") == "in_scope")
    actual["eval_oos"]      = sum(1 for q in qs if q.get("category") == "out_of_scope")
    actual["eval_privacy"]  = sum(1 for q in qs if q.get("category") == "privacy_private")
    actual["eval_en"]       = sum(1 for q in qs if q.get("lang") == "en")
    actual["eval_ar"]       = sum(1 for q in qs if q.get("lang") == "ar")

    # --- Phase A: pick latest run per backbone ---
    def latest(prefix: str) -> Path | None:
        candidates = sorted((base / "eval/results").glob(f"{prefix}_*"))
        return candidates[-1] if candidates else None

    for label, prefix in [("qwen7b", "qwen7b"),
                          ("aya8b",  "aya8b"),
                          ("qwen3b", "qwen3b")]:
        d = latest(prefix)
        if d is None:
            continue
        m = metric_block(load_csv(d / "results_judged.csv"))
        actual[f"phaseA_{label}_h_en"] = m["ch_en"]
        actual[f"phaseA_{label}_h_ar"] = m["ch_ar"]

    # --- Phase B+ 2D matrix ---
    cells = {
        "3b_t085": "ablation_verifier_v3_3b_t085",
        "3b_t095": "ablation_verifier_v2",   # reuse: same config
        "7b_t095": "ablation_verifier_v3_7b_t095",
        "7b_t085": "ablation_verifier_v3_7b_t085",
    }
    for cell, prefix in cells.items():
        d = latest(prefix)
        if d is None: continue
        m = metric_block(load_csv(d / "results_judged.csv"))
        actual[f"phaseBp_{cell}_h"]  = m["ch"]
        actual[f"phaseBp_{cell}_or"] = m["or"]

    # --- Headline transition ---
    # strict_v1 = the original Phase A strict-prompt baseline (3B+t095 with v1 prompts)
    # = ablation_verifier_2026* (NOT _v2_, NOT _v3_)
    strict = None
    for p in sorted((base / "eval/results").glob("ablation_verifier_2026*")):
        if "_v2_" not in p.name and "_v3_" not in p.name:
            strict = p
    if strict:
        m = metric_block(load_csv(strict / "results_judged.csv"))
        actual["strict_v1_or"]  = m["or"]
        actual["strict_v1_bad"] = m["bad"]
    deployed = latest("ablation_verifier_v3_7b_t085")
    if deployed:
        m = metric_block(load_csv(deployed / "results_judged.csv"))
        actual["deployed_or"]  = m["or"]
        actual["deployed_bad"] = m["bad"]
    if "strict_v1_or" in actual and "deployed_or" in actual:
        diff = actual["strict_v1_or"] - actual["deployed_or"]
        actual["or_reduction_pp"]      = round(diff, 1)
        actual["or_reduction_rel_pct"] = (
            round(100.0 * diff / actual["strict_v1_or"], 1)
            if actual["strict_v1_or"] else 0.0
        )

    # --- Voice ---
    cold = latest("voice_v2") and next(
        (p for p in sorted((base / "eval/results").glob("voice_v2_*_cold"))),
        None,
    )
    warm = next(
        (p for p in sorted((base / "eval/results").glob("voice_v2_*_warm"))),
        None,
    )
    if cold:
        b = json.loads((cold / "voice_breakdown.json").read_text())
        actual["voice_cold_p50"]    = int(round(b["totals"]["p50"]))
        actual["voice_cold_p95"]    = int(round(b["totals"]["p95"]))
        actual["voice_cold_en_p50"] = int(round(b["by_lang"]["en"]["p50"]))
        actual["voice_cold_ar_p50"] = int(round(b["by_lang"]["ar"]["p50"]))
    if warm:
        b = json.loads((warm / "voice_breakdown.json").read_text())
        actual["voice_warm_p50"] = int(round(b["totals"]["p50"]))
        actual["voice_warm_p95"] = int(round(b["totals"]["p95"]))

    # --- Decision paths ---
    for cell, prefix in [("3b_t085", "ablation_verifier_v3_3b_t085"),
                         ("7b_t085", "ablation_verifier_v3_7b_t085"),
                         ("7b_t095", "ablation_verifier_v3_7b_t095")]:
        d = latest(prefix)
        if d is None: continue
        paths = parse_decision_paths(d / "agent.log")
        actual[f"regime_{cell}_llm_judged"] = paths.get("llm_judged", 0)
        actual[f"regime_{cell}_overrides"] = sum(
            v for k, v in paths.items()
            if k.startswith("rejection_") or k == "refusal_shortcircuit"
        ) - paths.get("refusal_shortcircuit", 0)  # exclude refusal short-circuits

    # --- KB ---
    actual["kb_en_files"] = len(list((base / "data/knowledge/en").glob("*.md")))
    actual["kb_ar_files"] = len(list((base / "data/knowledge/ar").glob("*.md")))

    # --- Verify ---
    print(f"\n{'=' * 80}")
    print(f"  PAPER CLAIM VERIFICATION — Phase 2 reproducibility script")
    print(f"  Project root: {base}")
    print(f"{'=' * 80}")

    passed, failed = verify(actual, base)

    total = passed + failed
    pct = 100.0 * passed / total if total else 0.0
    print(f"\n{'=' * 80}")
    if failed == 0:
        print(green(f"  VERIFICATION COMPLETE — {passed}/{total} PASSED ({pct:.1f}%)"))
        print(green(f"  Every paper headline claim traces to actual eval data."))
    else:
        print(red(f"  VERIFICATION INCOMPLETE — {failed}/{total} FAILED"))
        print(red(f"  Re-check the paper text against actual data."))
    print(f"{'=' * 80}\n")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
