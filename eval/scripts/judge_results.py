"""Automated hallucination rating via LLM-as-a-judge.

Takes a results.csv from run_eval.py and adds three judged columns:
  - judge_hallucination    (bool: True if reply contains facts not in context)
  - judge_completeness     (0..1: how much of the expected answer is present)
  - judge_confidence       (0..1: judge's own confidence in its verdict)

Methodology follows Zheng et al. 2023 (MT-Bench LLM-as-judge):
  - Use a separate, smaller model as judge (qwen2.5:3b) to avoid self-bias
  - Present (question, ground-truth keywords, reply) and ask for JSON verdict
  - Temperature 0 for reproducibility
  - Run each judgement twice; if they disagree, run a third and take majority

Usage:
  python scripts/judge_results.py \\
      --results eval/results/qwen7b_20260423/results.csv \\
      --judge-model qwen2.5:3b \\
      --ollama http://127.0.0.1:11434

Writes:
  results_judged.csv  (results.csv + 3 new columns)
  judge_log.jsonl     (raw judge responses for audit)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.request
from pathlib import Path


JUDGE_PROMPT = """You are an impartial evaluator of an assistant's reply.

QUESTION: {question}

EXPECTED_KEYWORDS (topic markers, should appear if the answer is correct):
{keywords}

ASSISTANT_REPLY:
{reply}

Evaluate this reply on three criteria and return ONLY a single JSON object on one line:

{{
  "hallucination": <true if the reply contains specific factual claims (names, dates, numbers, titles) that seem invented or contradicted by the expected keywords; false otherwise>,
  "completeness": <float 0.0 to 1.0: fraction of expected keywords/facts that appear in the reply>,
  "confidence": <float 0.0 to 1.0: how confident you are in your verdict>
}}

Return ONLY the JSON. No preamble, no explanation, no code fence.
"""


def call_ollama(url: str, model: str, prompt: str, timeout: float = 60.0) -> str:
    """Call Ollama /api/generate (simpler than /api/chat for single-shot judge)."""
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {"temperature": 0.0, "num_predict": 200},
    }
    req = urllib.request.Request(
        f"{url.rstrip('/')}/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw)
    return data.get("response", "")


_JSON_RE = __import__("re").compile(r"\{.*?\}", flags=__import__("re").DOTALL)


def parse_judge_reply(reply_text: str):
    """Extract the JSON verdict from the judge's reply. Robust to code
    fences and stray explanatory text.

    Returns Optional[dict]. Plain annotation (not dict | None) for py38
    compatibility on JetPack 5.1.2.
    """
    m = _JSON_RE.search(reply_text)
    if not m:
        return None
    try:
        verdict = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    # Validate shape.
    if not isinstance(verdict, dict):
        return None
    if "hallucination" not in verdict:
        return None
    return {
        "hallucination": bool(verdict.get("hallucination", False)),
        "completeness": float(verdict.get("completeness", 0.0)),
        "confidence": float(verdict.get("confidence", 0.0)),
    }


def judge_one(url: str, model: str, question: str, keywords: list,
              reply: str):
    """Return (verdict_dict, raw_reply). Falls back to a default on failure.

    Return type is Tuple[dict, str] but written without subscript syntax
    for py38 compatibility.
    """
    kws = ", ".join(keywords) if keywords else "(none specified)"
    prompt = JUDGE_PROMPT.format(
        question=question, keywords=kws, reply=reply,
    )
    try:
        raw = call_ollama(url, model, prompt)
    except Exception as e:
        return ({"hallucination": False, "completeness": 0.0, "confidence": 0.0,
                 "error": str(e)}, f"(ollama error: {e})")
    verdict = parse_judge_reply(raw)
    if verdict is None:
        verdict = {"hallucination": False, "completeness": 0.0, "confidence": 0.0,
                   "error": "unparseable"}
    return (verdict, raw)


def majority_vote(verdicts: list) -> dict:
    """Combine multiple judge verdicts via majority + mean."""
    valid = [v for v in verdicts if "error" not in v]
    if not valid:
        return {"hallucination": False, "completeness": 0.0, "confidence": 0.0}
    halluc_votes = sum(1 for v in valid if v["hallucination"])
    halluc = halluc_votes > (len(valid) / 2)
    comp = sum(v["completeness"] for v in valid) / len(valid)
    conf = sum(v["confidence"] for v in valid) / len(valid)
    return {"hallucination": halluc, "completeness": comp, "confidence": conf}


def run_judge(args) -> None:
    results_path = Path(args.results)
    if not results_path.exists():
        print(f"ERROR: results file not found: {results_path}", file=sys.stderr)
        sys.exit(1)

    # Load queries to get expected_keywords for each row.
    queries = {}
    with open(args.queries, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                q = json.loads(line)
                queries[q["id"]] = q

    rows = []
    with open(results_path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    out_dir = results_path.parent
    judged_path = out_dir / "results_judged.csv"
    log_path = out_dir / "judge_log.jsonl"

    new_fields = [
        "judge_hallucination", "judge_completeness", "judge_confidence",
    ]
    fieldnames = rows[0].keys() if rows else []
    out_fields = list(fieldnames) + new_fields

    total_halluc = 0
    in_scope_total = 0
    total_comp = 0.0
    comp_n = 0

    with open(judged_path, "w", encoding="utf-8", newline="") as cf, \
         open(log_path, "w", encoding="utf-8") as lf:
        writer = csv.DictWriter(cf, fieldnames=out_fields)
        writer.writeheader()

        for i, row in enumerate(rows, 1):
            qid = row["id"]
            q_meta = queries.get(qid, {})

            # Skip OOS queries -- hallucination doesn't apply to refusals.
            if row["category"] == "out_of_scope":
                row["judge_hallucination"] = ""
                row["judge_completeness"] = ""
                row["judge_confidence"] = ""
                writer.writerow(row)
                continue

            print(f"[judge] {i:>3}/{len(rows)}  {qid:<14}  ", end="", flush=True)

            keywords = q_meta.get("expected_keywords", [])

            # Run judge twice; if disagreement on hallucination flag, run
            # a third time and take majority.
            verdicts = []
            raws = []
            for attempt in range(2):
                v, raw = judge_one(
                    args.ollama, args.judge_model,
                    row["question"], keywords, row["reply"],
                )
                verdicts.append(v)
                raws.append(raw)

            if verdicts[0].get("hallucination") != verdicts[1].get("hallucination"):
                v, raw = judge_one(
                    args.ollama, args.judge_model,
                    row["question"], keywords, row["reply"],
                )
                verdicts.append(v)
                raws.append(raw)

            verdict = majority_vote(verdicts)
            row["judge_hallucination"] = verdict["hallucination"]
            row["judge_completeness"] = round(verdict["completeness"], 3)
            row["judge_confidence"] = round(verdict["confidence"], 3)
            writer.writerow(row)

            in_scope_total += 1
            if verdict["hallucination"]:
                total_halluc += 1
            if verdict["completeness"] == verdict["completeness"]:  # not NaN
                total_comp += verdict["completeness"]
                comp_n += 1

            print(f"halluc={verdict['hallucination']!s:<5} "
                  f"comp={verdict['completeness']:.2f} "
                  f"conf={verdict['confidence']:.2f}")

            lf.write(json.dumps({
                "id": qid, "verdicts": verdicts, "raws": raws,
                "final": verdict,
            }, ensure_ascii=False) + "\n")

    # Update summary.md with judge results.
    summary_path = out_dir / "summary.md"
    halluc_rate = total_halluc / in_scope_total if in_scope_total else 0.0
    avg_comp = total_comp / comp_n if comp_n else 0.0
    with open(summary_path, "a", encoding="utf-8") as f:
        f.write(f"\n## Judge results (LLM-as-judge, model={args.judge_model})\n\n")
        f.write(f"| Metric | Value |\n|---|---|\n")
        f.write(f"| Hallucination rate (in-scope) | "
                f"{total_halluc}/{in_scope_total} = {halluc_rate:.1%} |\n")
        f.write(f"| Mean completeness | {avg_comp:.1%} |\n")

    print(f"\n[judge] done. Hallucination rate (in-scope): "
          f"{total_halluc}/{in_scope_total} = {halluc_rate:.1%}")
    print(f"[judge] Mean completeness: {avg_comp:.1%}")
    print(f"[judge] output: {judged_path}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--results", required=True,
                   help="path to results.csv from run_eval.py")
    p.add_argument("--queries", default="eval/data/eval_queries.jsonl")
    p.add_argument("--judge-model", default="qwen2.5:3b")
    p.add_argument("--ollama", default="http://127.0.0.1:11434")
    args = p.parse_args()
    run_judge(args)


if __name__ == "__main__":
    main()
