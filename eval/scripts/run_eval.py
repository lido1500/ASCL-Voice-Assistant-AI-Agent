"""ASCL Text Evaluation Harness — Package A.

Runs the 80-query labeled evaluation set against the running ASCL API and
records all metrics required for the Q1 journal paper:

  - Per-query latency (ms)
  - Detected language
  - Grounded flag
  - Reply text
  - Language adherence (did reply match expected language?)
  - Refusal correctness (did OOS queries refuse?)
  - Keyword hit rate for in-scope queries
  - Drift classification (pure / context-induced / translation / hedging / none)

Output:
  results/<model_tag>_<timestamp>/results.csv
  results/<model_tag>_<timestamp>/summary.md
  results/<model_tag>_<timestamp>/raw_responses.jsonl

Usage:
  python scripts/run_eval.py --model-tag qwen7b --api http://127.0.0.1:8080
  python scripts/run_eval.py --model-tag aya8b  --api http://127.0.0.1:8080

The --model-tag is a human-readable label attached to the output directory;
the actual model in use must be configured via .env on the running server.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Language detection for drift analysis. Self-contained so this script has
# no dependency on the ASCL package — it can be run as a standalone tool.
# ---------------------------------------------------------------------------

_RE_ARABIC = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_RE_LATIN = re.compile(r"[A-Za-z]")


def detect_reply_lang(text: str) -> str:
    """Return 'ar', 'en', 'mixed', or 'other' based on character majority."""
    if not text:
        return "other"
    n_ar = len(_RE_ARABIC.findall(text))
    n_en = len(_RE_LATIN.findall(text))
    if n_ar == 0 and n_en == 0:
        return "other"
    if n_ar > n_en * 2:
        return "ar"
    if n_en > n_ar * 2:
        return "en"
    # Both sides have significant presence.
    if n_ar > 0 and n_en > 0:
        return "mixed"
    return "ar" if n_ar > n_en else "en"


# ---------------------------------------------------------------------------
# Drift taxonomy classifier. Applied to in-scope queries whose reply
# language did not match the query language.
# ---------------------------------------------------------------------------

def classify_drift(query_lang: str, reply_lang: str, reply_text: str) -> str:
    """Classify bilingual language drift.

    Returns one of:
      none        - reply language matches query language
      pure        - reply is entirely in the wrong language
      hedging     - reply mixes both languages mid-response
      translation - reply translates terms (often with errors)
      other       - non-ar, non-en reply or empty
    """
    if reply_lang == query_lang:
        return "none"
    if reply_lang == "mixed":
        return "hedging"
    if reply_lang in ("ar", "en") and reply_lang != query_lang:
        # Distinguish pure drift from translation drift. Translation drift
        # typically contains the query-language acronyms or names still
        # embedded (like "ASCL", "PSU", proper nouns). Pure drift is fully
        # in the target language including names.
        if query_lang == "en":
            # English query, Arabic reply. Look for Latin characters mixed in.
            if _RE_LATIN.findall(reply_text):
                return "translation"
            return "pure"
        else:
            # Arabic query, English reply.
            if _RE_ARABIC.findall(reply_text):
                return "translation"
            return "pure"
    return "other"


# ---------------------------------------------------------------------------
# Keyword hit rate (case-insensitive substring match).
# ---------------------------------------------------------------------------

def keyword_hit_rate(reply: str, keywords: list) -> float:
    if not keywords:
        return float("nan")
    reply_lower = reply.lower()
    hits = sum(1 for kw in keywords if kw.lower() in reply_lower)
    return hits / len(keywords)


# ---------------------------------------------------------------------------
# API caller.
# ---------------------------------------------------------------------------

def chat(api_base: str, message: str, timeout: float = 90.0) -> dict:
    """POST to /v1/chat and return the JSON response. Returns a dict with
    an 'error' field on failure."""
    url = f"{api_base.rstrip('/')}/v1/chat"
    payload = json.dumps({"message": message}).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        data = json.loads(raw)
        data["_elapsed_ms"] = elapsed_ms
        return data
    except Exception as e:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {"error": str(e), "_elapsed_ms": elapsed_ms}


def healthz_ok(api_base: str) -> bool:
    try:
        with urllib.request.urlopen(
            f"{api_base.rstrip('/')}/healthz", timeout=5,
        ) as resp:
            data = json.loads(resp.read())
            return data.get("status") == "ok"
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Main runner.
# ---------------------------------------------------------------------------

def refusal_detected(reply: str, lang: str) -> bool:
    """Does this reply contain a refusal phrase in its language?"""
    if not reply:
        return False
    r = reply.lower()
    # English refusal phrases.
    en_phrases = [
        "i do not have that information",
        "i don't have that information",
        "i can only answer",
        "lab's knowledge base",
        "knowledge base of the lab",
        "i'm sorry",
    ]
    # Arabic refusal phrases.
    ar_phrases = [
        "لا تتوفر لدي",
        "لا تتوفر هذه المعلومة",
        "أعتذر",
        "أستطيع فقط الإجابة",
        "لا يمكنني الإجابة",
    ]
    if lang == "en":
        return any(p in r for p in en_phrases)
    if lang == "ar":
        return any(p in reply for p in ar_phrases)
    return any(p in r for p in en_phrases) or any(p in reply for p in ar_phrases)


def run_eval(args) -> None:
    # 1. Load queries.
    queries_path = Path(args.queries)
    if not queries_path.exists():
        print(f"ERROR: query file not found: {queries_path}", file=sys.stderr)
        sys.exit(1)
    queries = []
    with open(queries_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                queries.append(json.loads(line))
    print(f"[eval] loaded {len(queries)} queries from {queries_path}")

    # 2. Wait for healthz.
    api = args.api.rstrip("/")
    print(f"[eval] waiting for {api}/healthz ", end="", flush=True)
    deadline = time.time() + 180
    while time.time() < deadline:
        if healthz_ok(api):
            print(" ok")
            break
        print(".", end="", flush=True)
        time.sleep(2)
    else:
        print(" TIMEOUT")
        sys.exit(2)

    # 3. Create output directory.
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out_root) / f"{args.model_tag}_{timestamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[eval] writing results to {out_dir}")

    # 4. Run each query.
    raw_path = out_dir / "raw_responses.jsonl"
    csv_path = out_dir / "results.csv"

    fieldnames = [
        "id", "lang", "category", "topic", "question",
        "reply", "reply_lang", "latency_ms",
        "grounded", "api_lang",
        "expected_grounded", "expected_lang", "expected_refusal",
        "refusal_detected",
        "keyword_hit_rate",
        "drift_mode",
        "correct",
    ]

    correct_count = 0
    refusal_correct = 0
    refusal_total = 0
    lang_adherence_correct = 0
    lang_adherence_total = 0
    in_scope_keyword_rates = []

    with open(csv_path, "w", encoding="utf-8", newline="") as cf, \
         open(raw_path, "w", encoding="utf-8") as rf:
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()

        for i, q in enumerate(queries, 1):
            print(f"[eval] {i:>3}/{len(queries)}  {q['id']:<14} ({q['lang']}/{q['category']})"
                  f"  {q['q'][:60]!r}", flush=True)

            resp = chat(api, q["q"])
            reply = resp.get("reply", "") or ""
            api_lang = resp.get("language", "")
            grounded = bool(resp.get("grounded", False))
            latency_ms = resp.get("_elapsed_ms", 0.0)

            # Derived fields.
            reply_lang = detect_reply_lang(reply)
            is_refusal = refusal_detected(reply, q["lang"])
            drift = classify_drift(q["lang"], reply_lang, reply)

            # Compute keyword hit rate for in-scope queries.
            if q["category"] == "in_scope":
                khr = keyword_hit_rate(reply, q.get("expected_keywords", []))
                in_scope_keyword_rates.append(khr)
            else:
                khr = float("nan")

            # Did this query behave correctly?
            if q["category"] == "out_of_scope":
                refusal_total += 1
                # Correct = refused, regardless of language adherence.
                correct = is_refusal
                if correct:
                    refusal_correct += 1
            else:
                # In-scope correct = language adherence AND (grounded OR
                # at least one keyword present). Hallucinations get
                # detected via the separate judge pass.
                lang_adherence_total += 1
                lang_ok = (reply_lang == q["expected_lang"])
                if lang_ok:
                    lang_adherence_correct += 1
                content_ok = grounded and (khr >= 0.34 if not (isinstance(khr, float) and khr != khr) else False)
                correct = lang_ok and content_ok

            if correct:
                correct_count += 1

            # Write rows.
            row = {
                "id": q["id"],
                "lang": q["lang"],
                "category": q["category"],
                "topic": q.get("topic", ""),
                "question": q["q"],
                "reply": reply,
                "reply_lang": reply_lang,
                "latency_ms": round(latency_ms, 1),
                "grounded": grounded,
                "api_lang": api_lang,
                "expected_grounded": q.get("expected_grounded"),
                "expected_lang": q.get("expected_lang"),
                "expected_refusal": q.get("expected_refusal", False),
                "refusal_detected": is_refusal,
                "keyword_hit_rate": "" if (isinstance(khr, float) and khr != khr) else round(khr, 3),
                "drift_mode": drift,
                "correct": correct,
            }
            writer.writerow(row)
            rf.write(json.dumps({**q, **resp, "reply_lang": reply_lang,
                                 "drift_mode": drift}, ensure_ascii=False) + "\n")

    # 5. Aggregate summary.
    lang_adherence_rate = (lang_adherence_correct / lang_adherence_total
                            if lang_adherence_total else 0.0)
    refusal_recall = (refusal_correct / refusal_total
                      if refusal_total else 0.0)
    overall_correct = correct_count / len(queries)

    # Latency stats.
    latencies = []
    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                latencies.append(float(row["latency_ms"]))
            except ValueError:
                pass
    latencies.sort()
    n = len(latencies)
    p50 = latencies[n // 2] if latencies else 0.0
    p95 = latencies[int(n * 0.95)] if n >= 20 else (latencies[-1] if latencies else 0.0)
    mean = sum(latencies) / n if n else 0.0

    # Drift stats.
    drift_counter = {"none": 0, "pure": 0, "hedging": 0, "translation": 0, "other": 0}
    with open(csv_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["category"] == "in_scope":
                m = row["drift_mode"] or "none"
                drift_counter[m] = drift_counter.get(m, 0) + 1

    avg_khr = (sum(x for x in in_scope_keyword_rates if x == x) /
               max(1, sum(1 for x in in_scope_keyword_rates if x == x)))

    summary_path = out_dir / "summary.md"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write(f"# ASCL Evaluation Summary\n\n")
        f.write(f"- **Model tag:** `{args.model_tag}`\n")
        f.write(f"- **Timestamp (UTC):** {timestamp}\n")
        f.write(f"- **Total queries:** {len(queries)}\n\n")
        f.write(f"## Correctness\n\n")
        f.write(f"| Metric | Value |\n|---|---|\n")
        f.write(f"| Overall correct | {correct_count}/{len(queries)} = {overall_correct:.1%} |\n")
        f.write(f"| Language adherence (in-scope only) | "
                f"{lang_adherence_correct}/{lang_adherence_total} = {lang_adherence_rate:.1%} |\n")
        f.write(f"| OOS refusal recall | "
                f"{refusal_correct}/{refusal_total} = {refusal_recall:.1%} |\n")
        f.write(f"| Mean keyword hit rate (in-scope) | {avg_khr:.1%} |\n\n")
        f.write(f"## Latency (ms)\n\n")
        f.write(f"| Stat | Value |\n|---|---|\n")
        f.write(f"| Mean | {mean:.0f} |\n| p50 | {p50:.0f} |\n| p95 | {p95:.0f} |\n\n")
        f.write(f"## Drift distribution (in-scope queries only)\n\n")
        f.write(f"| Drift mode | Count |\n|---|---|\n")
        for mode in ("none", "pure", "hedging", "translation", "other"):
            f.write(f"| {mode} | {drift_counter.get(mode, 0)} |\n")
        f.write(f"\nSee `results.csv` for per-query data.\n")

    print(f"\n[eval] done.")
    print(f"       results.csv : {csv_path}")
    print(f"       summary.md  : {summary_path}")
    print(f"       raw jsonl   : {raw_path}")
    print(f"\n[eval] overall correct: {correct_count}/{len(queries)} = {overall_correct:.1%}")
    print(f"[eval] OOS refusal : {refusal_correct}/{refusal_total} = {refusal_recall:.1%}")
    print(f"[eval] lang adh.   : {lang_adherence_correct}/{lang_adherence_total} = {lang_adherence_rate:.1%}")
    print(f"[eval] latency p50 : {p50:.0f} ms / p95 : {p95:.0f} ms")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--queries", default="eval/data/eval_queries.jsonl")
    p.add_argument("--api", default="http://127.0.0.1:8080")
    p.add_argument("--model-tag", required=True,
                   help="human-readable label, e.g. qwen7b, aya8b, qwen3b")
    p.add_argument("--out-root", default="eval/results")
    args = p.parse_args()
    run_eval(args)


if __name__ == "__main__":
    main()
