#!/usr/bin/env python3
"""Benchmark an Ollama model across a fixed bilingual prompt set.

Measures time-to-first-token (TTFT) and tokens/sec over N runs. Run on the
Jetson with jetson_clocks active for stable numbers.

Usage:
    python scripts/benchmark_llm.py --model qwen3:8b --runs 3
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from typing import Dict, List

import httpx


PROMPTS = {
    "en": [
        "In one sentence, what is the ASCL lab?",
        "List three research areas in robotics.",
        "Explain what RAG means in machine learning.",
    ],
    "ar": [
        "ما هو مختبر ASCL باختصار؟",
        "اذكر ثلاث مجالات بحثية في الروبوتات.",
        "اشرح مفهوم الاسترجاع المعزز للتوليد في الذكاء الاصطناعي.",
    ],
}


async def one_run(client: httpx.AsyncClient, base: str, model: str,
                  prompt: str) -> Dict[str, float]:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": True,
        "options": {"temperature": 0.2, "num_predict": 256},
    }
    t0 = time.perf_counter()
    ttft = None
    total_tokens = 0
    async with client.stream("POST", f"{base}/api/chat", json=payload) as r:
        r.raise_for_status()
        async for line in r.aiter_lines():
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ttft is None and obj.get("message", {}).get("content"):
                ttft = time.perf_counter() - t0
            if obj.get("message", {}).get("content"):
                # Approximate token count by whitespace split.
                total_tokens += len(obj["message"]["content"].split())
            if obj.get("done"):
                break
    total_time = time.perf_counter() - t0
    return {
        "ttft_s": ttft or total_time,
        "total_s": total_time,
        "tokens": total_tokens,
        "tps": total_tokens / total_time if total_time > 0 else 0.0,
    }


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--base", default="http://127.0.0.1:11434")
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()

    results: List[Dict] = []
    timeout = httpx.Timeout(120.0, connect=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for lang, prompts in PROMPTS.items():
            for p in prompts:
                for _ in range(args.runs):
                    r = await one_run(client, args.base, args.model, p)
                    r["lang"] = lang
                    r["prompt"] = p
                    results.append(r)
                    print(f"[{lang}] ttft={r['ttft_s']:.2f}s "
                          f"tps={r['tps']:.1f} :: {p[:40]}")

    ttfts = [r["ttft_s"] for r in results]
    tpss = [r["tps"] for r in results]
    print("\n=== Summary ===")
    print(f"model:   {args.model}")
    print(f"runs:    {len(results)}")
    print(f"TTFT:    median={statistics.median(ttfts):.2f}s "
          f"mean={statistics.mean(ttfts):.2f}s")
    print(f"Tok/s:   median={statistics.median(tpss):.1f} "
          f"mean={statistics.mean(tpss):.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
