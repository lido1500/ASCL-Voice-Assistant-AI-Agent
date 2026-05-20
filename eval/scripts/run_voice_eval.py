"""Voice evaluation harness — asks the operator to speak each query into
the mic, captures STT transcription, and measures end-to-end latency and
STT word error rate (WER) against the reference text.

Depends on the ASCL package: reuses the existing MicStream, WhisperSTT,
and the API /v1/chat endpoint. Does NOT speak the replies back (text-only
output for logging).

Usage:
  python eval/scripts/run_voice_eval.py \\
      --queries eval/data/voice_queries.jsonl \\
      --api http://127.0.0.1:8080 \\
      --out-root eval/voice_results

Flow per query:
  1. Print the reference text the operator should read aloud
  2. Wait for ENTER, then arm the mic
  3. Capture one utterance (VAD-based)
  4. Transcribe with Whisper
  5. Compute WER against reference
  6. Send STT text to /v1/chat and measure API latency
  7. Write row to CSV

After completion:
  voice_results.csv  — per-query STT text, WER, API reply, latency
  voice_summary.md   — aggregated WER, latency, refusal accuracy

This is an INTERACTIVE script. Run when no one else is using the mic.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# Word Error Rate (Levenshtein / edit distance on token sequences).
# ---------------------------------------------------------------------------

def normalize_for_wer(text: str) -> list:
    """Tokenize for WER. Lowercases for English, strips trailing punctuation,
    keeps Arabic as-is (Whisper returns Arabic tokens in unicode)."""
    if not text:
        return []
    import re
    # Split on whitespace.
    tokens = re.split(r"\s+", text.strip())
    # Remove surrounding punctuation (Latin + Arabic).
    cleaned = []
    punct = ".,!?;:\"'()[]{}؟،؛"
    for t in tokens:
        t = t.strip(punct).lower()
        if t:
            cleaned.append(t)
    return cleaned


def wer(reference: str, hypothesis: str) -> float:
    """Standard word error rate = (S + D + I) / N_ref."""
    ref = normalize_for_wer(reference)
    hyp = normalize_for_wer(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    # Dynamic programming edit distance.
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            if ref[i - 1] == hyp[j - 1]:
                d[i][j] = d[i - 1][j - 1]
            else:
                d[i][j] = 1 + min(
                    d[i - 1][j],       # deletion
                    d[i][j - 1],       # insertion
                    d[i - 1][j - 1],   # substitution
                )
    return d[n][m] / n


# ---------------------------------------------------------------------------
# API caller (same endpoint as text eval).
# ---------------------------------------------------------------------------

def chat(api_base: str, message: str, timeout: float = 90.0) -> dict:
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
        data = json.loads(raw)
        data["_elapsed_ms"] = (time.perf_counter() - t0) * 1000.0
        return data
    except Exception as e:
        return {"error": str(e),
                "_elapsed_ms": (time.perf_counter() - t0) * 1000.0}


# ---------------------------------------------------------------------------
# Voice capture via the ASCL package.
# ---------------------------------------------------------------------------

async def capture_one_utterance_and_transcribe():
    """Return (stt_text, lang, prob, capture_ms, transcribe_ms)."""
    # Lazy imports so this script can be imported for dry-run without the
    # full ASCL audio stack.
    from ascl.audio.mic import MicStream
    from ascl.audio.stt import WhisperSTT
    from ascl.core.types import Language

    mic = MicStream()
    stt = WhisperSTT()

    await mic.start()
    try:
        t0 = time.perf_counter()
        utterance = None
        async for audio in mic.utterances():
            utterance = audio
            break
        capture_ms = (time.perf_counter() - t0) * 1000.0
    finally:
        await mic.stop()

    if utterance is None:
        return "", "unknown", 0.0, 0.0, 0.0

    t1 = time.perf_counter()
    text, lang, prob = await stt.transcribe(utterance)
    transcribe_ms = (time.perf_counter() - t1) * 1000.0

    return text, lang.value if hasattr(lang, "value") else str(lang), prob, capture_ms, transcribe_ms


# ---------------------------------------------------------------------------
# Main.
# ---------------------------------------------------------------------------

async def run_voice_eval(args) -> None:
    queries_path = Path(args.queries)
    if not queries_path.exists():
        print(f"ERROR: query file not found: {queries_path}", file=sys.stderr)
        sys.exit(1)
    queries = [json.loads(l) for l in queries_path.read_text().splitlines() if l.strip()]
    print(f"[voice-eval] loaded {len(queries)} queries")

    # Wait for healthz.
    print(f"[voice-eval] waiting for {args.api}/healthz ", end="", flush=True)
    deadline = time.time() + 180
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{args.api}/healthz", timeout=5) as r:
                data = json.loads(r.read())
                if data.get("status") == "ok":
                    print(" ok")
                    break
        except Exception:
            pass
        print(".", end="", flush=True)
        time.sleep(2)
    else:
        print(" TIMEOUT")
        sys.exit(2)

    # Output dir.
    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out_root) / f"voice_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "voice_results.csv"

    fieldnames = [
        "id", "lang", "category", "reference",
        "stt_text", "stt_lang", "stt_prob", "wer",
        "capture_ms", "transcribe_ms", "api_latency_ms", "total_ms",
        "reply", "reply_lang", "api_grounded", "refusal_detected",
    ]

    with open(csv_path, "w", encoding="utf-8", newline="") as cf:
        writer = csv.DictWriter(cf, fieldnames=fieldnames)
        writer.writeheader()

        for i, q in enumerate(queries, 1):
            print()
            print("=" * 70)
            print(f"Query {i}/{len(queries)}  [{q['id']}  lang={q['lang']}  cat={q['category']}]")
            print(f"PLEASE SPEAK:  {q['q']!r}")
            print("=" * 70)
            input("Press ENTER when ready to speak (mic will arm), then speak clearly...")

            try:
                stt_text, stt_lang, stt_prob, cap_ms, trx_ms = \
                    await capture_one_utterance_and_transcribe()
            except Exception as e:
                print(f"[voice-eval] capture failed: {e}")
                stt_text, stt_lang, stt_prob, cap_ms, trx_ms = "", "unknown", 0.0, 0.0, 0.0

            w = wer(q["q"], stt_text) if stt_text else 1.0
            print(f"  STT:  {stt_text!r}  (lang={stt_lang}, WER={w:.2f})")
            print(f"  TIME: capture={cap_ms:.0f}ms  transcribe={trx_ms:.0f}ms")

            # Send STT text to API (even if WER is high -- we want to measure
            # the robot's behavior on realistic STT output).
            if stt_text:
                resp = chat(args.api, stt_text)
            else:
                resp = {"reply": "", "language": "unknown", "grounded": False,
                        "_elapsed_ms": 0.0}
            api_ms = resp.get("_elapsed_ms", 0.0)
            reply = resp.get("reply", "")
            reply_lang = resp.get("language", "")
            grounded = resp.get("grounded", False)
            print(f"  API:  {api_ms:.0f}ms  grounded={grounded}")
            print(f"  REPLY: {reply[:100]!r}")

            # Refusal detection (same heuristic as text eval).
            import re
            r_lower = reply.lower()
            en_p = ["i do not have", "i don't have", "i can only answer",
                    "lab's knowledge base", "i'm sorry"]
            ar_p = ["لا تتوفر لدي", "أعتذر", "أستطيع فقط", "لا يمكنني"]
            is_refusal = any(p in r_lower for p in en_p) or any(p in reply for p in ar_p)

            total_ms = cap_ms + trx_ms + api_ms

            writer.writerow({
                "id": q["id"], "lang": q["lang"], "category": q["category"],
                "reference": q["q"],
                "stt_text": stt_text, "stt_lang": stt_lang,
                "stt_prob": round(stt_prob, 3), "wer": round(w, 3),
                "capture_ms": round(cap_ms, 1),
                "transcribe_ms": round(trx_ms, 1),
                "api_latency_ms": round(api_ms, 1),
                "total_ms": round(total_ms, 1),
                "reply": reply, "reply_lang": reply_lang,
                "api_grounded": grounded,
                "refusal_detected": is_refusal,
            })

    # Summarize.
    rows = []
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    def mean(xs):
        xs = [float(x) for x in xs if x != ""]
        return sum(xs) / len(xs) if xs else 0.0

    wers_en = [r["wer"] for r in rows if r["lang"] == "en"]
    wers_ar = [r["wer"] for r in rows if r["lang"] == "ar"]
    lat_cap = [r["capture_ms"] for r in rows]
    lat_trx = [r["transcribe_ms"] for r in rows]
    lat_api = [r["api_latency_ms"] for r in rows]
    lat_tot = [r["total_ms"] for r in rows]

    # Refusal accuracy on OOS.
    oos = [r for r in rows if r["category"] == "out_of_scope"]
    oos_correct = sum(1 for r in oos if r["refusal_detected"].lower() == "true")

    summary_path = out_dir / "voice_summary.md"
    with open(summary_path, "w", encoding="utf-8") as f:
        f.write("# ASCL Voice Evaluation Summary\n\n")
        f.write(f"- Timestamp: {ts}\n")
        f.write(f"- Queries: {len(rows)}\n\n")
        f.write("## Word Error Rate\n\n")
        f.write(f"| Language | Mean WER |\n|---|---|\n")
        f.write(f"| English ({len(wers_en)} queries) | {mean(wers_en):.1%} |\n")
        f.write(f"| Arabic ({len(wers_ar)} queries) | {mean(wers_ar):.1%} |\n\n")
        f.write("## Latency (ms)\n\n")
        f.write("| Stage | Mean |\n|---|---|\n")
        f.write(f"| Capture (mic listen) | {mean(lat_cap):.0f} |\n")
        f.write(f"| Transcribe (Whisper) | {mean(lat_trx):.0f} |\n")
        f.write(f"| API (RAG + LLM)      | {mean(lat_api):.0f} |\n")
        f.write(f"| **End-to-end total** | **{mean(lat_tot):.0f}** |\n\n")
        f.write("## OOS refusal accuracy\n\n")
        f.write(f"| Metric | Value |\n|---|---|\n")
        f.write(f"| OOS queries | {len(oos)} |\n")
        f.write(f"| Correctly refused | {oos_correct}/{len(oos)} = "
                f"{(oos_correct / max(1, len(oos))):.1%} |\n")

    print()
    print(f"[voice-eval] done. Wrote {csv_path}")
    print(f"[voice-eval] summary: {summary_path}")
    print(f"[voice-eval] EN WER: {mean(wers_en):.1%}   AR WER: {mean(wers_ar):.1%}")
    print(f"[voice-eval] mean end-to-end: {mean(lat_tot):.0f} ms")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--queries", default="eval/data/voice_queries.jsonl")
    p.add_argument("--api", default="http://127.0.0.1:8080")
    p.add_argument("--out-root", default="eval/voice_results")
    args = p.parse_args()
    asyncio.run(run_voice_eval(args))


if __name__ == "__main__":
    main()
