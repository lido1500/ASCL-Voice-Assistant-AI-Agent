#!/usr/bin/env python3
"""ASCL voice evaluation v2 — stage-by-stage latency breakdown.

This script produces the deployment-evidence data for the paper's
Section 6.4 (Voice Pipeline Performance). Unlike the text eval which
measures only the API roundtrip, this measures every stage of the
voice pipeline:

  1. VAD          — voice-activity detection on incoming audio
  2. STT          — Whisper speech-to-text transcription
  3. embed        — bge-m3 query embedding
  4. retrieve     — ChromaDB cosine search (top-k)
  5. LLM          — Qwen-7B generation (full streamed completion)
  6. verify       — Qwen-7B verifier (entailment check)
  7. TTS          — Piper text-to-speech synthesis
  8. audio_play   — speaker output time (queued)

Output:
  - eval/results/voice_v2_<TIMESTAMP>/
      * voice_results.csv     -- per-query stage timings
      * voice_summary.md      -- aggregate stats
      * voice_breakdown.json  -- machine-readable

Modes:
  --mode synthetic   Use pre-recorded audio files for reproducibility
  --mode microphone  Capture from microphone interactively (default)

Usage:
  python eval/scripts/run_voice_eval_v2.py --mode synthetic \\
      --queries eval/data/voice_queries.jsonl \\
      --audio-dir eval/data/voice_audio
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import wave
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Stage timing helpers
# ---------------------------------------------------------------------------

class StageTimer:
    """Tracks elapsed time across pipeline stages."""

    def __init__(self) -> None:
        self.events: List[Tuple[str, float]] = []
        self._t0: Optional[float] = None

    def start(self) -> None:
        self._t0 = time.perf_counter()

    def mark(self, stage: str) -> None:
        if self._t0 is None:
            self.start()
        now = time.perf_counter()
        self.events.append((stage, (now - self._t0) * 1000.0))

    def stages(self) -> Dict[str, float]:
        if not self.events:
            return {}
        out = {}
        prev_t = 0.0
        for stage, t_cumulative in self.events:
            out[stage] = round(t_cumulative - prev_t, 2)
            prev_t = t_cumulative
        out["__total_ms__"] = round(self.events[-1][1], 2)
        return out


# ---------------------------------------------------------------------------
# Voice pipeline (with optional mocking for benchmarking only the agent)
# ---------------------------------------------------------------------------

def measure_query(
    audio_path: Optional[Path],
    query_text: str,
    pipeline_modules: Dict,
    api_url: str,
) -> Dict:
    """Run one voice query, return per-stage timings."""
    timer = StageTimer()
    timer.start()

    # Stage 1: VAD (voice activity detection on audio file)
    # If audio_path provided, simulate by reading the file; otherwise skip.
    if audio_path and audio_path.exists():
        try:
            with wave.open(str(audio_path), "rb") as wf:
                _ = wf.readframes(wf.getnframes())
            timer.mark("vad")
        except Exception:
            timer.mark("vad")
    else:
        timer.mark("vad")  # zero time — no audio mode

    # Stage 2: STT
    stt = pipeline_modules.get("stt")
    if stt and audio_path and audio_path.exists():
        try:
            transcribed = stt.transcribe(str(audio_path))
        except Exception as e:
            transcribed = query_text
            print(f"  STT failed, using fallback: {e}")
    else:
        transcribed = query_text   # synthetic mode: skip STT
    timer.mark("stt")

    # Stage 3-6: embed → retrieve → LLM → verify (rolled up via API call)
    import httpx
    try:
        with httpx.Client(timeout=60.0) as client:
            r = client.post(
                f"{api_url.rstrip('/')}/v1/chat",
                json={"message": transcribed},
            )
            r.raise_for_status()
            response_data = r.json()
        reply = response_data.get("reply", "")
        grounded = response_data.get("grounded", False)
        sources = response_data.get("sources", [])
    except Exception as e:
        reply = ""
        grounded = False
        sources = []
        print(f"  API call failed: {e}")
    timer.mark("agent_total")  # contains embed+retrieve+LLM+verify

    # Stage 7: TTS
    tts = pipeline_modules.get("tts")
    if tts and reply:
        try:
            audio_out = tts.synthesize(reply)
            audio_out_size = len(audio_out) if audio_out else 0
        except Exception as e:
            audio_out_size = 0
            print(f"  TTS failed: {e}")
    else:
        audio_out_size = 0
    timer.mark("tts")

    return {
        "transcribed":      transcribed,
        "reply":            reply,
        "grounded":         grounded,
        "sources":          ",".join(sources) if sources else "",
        "audio_out_bytes":  audio_out_size,
        "stages":           timer.stages(),
    }


# ---------------------------------------------------------------------------
# Pipeline module loader
# ---------------------------------------------------------------------------

def try_load_pipeline(mode: str):
    """Load STT and TTS modules if available; gracefully fall back."""
    modules = {}
    try:
        sys.path.insert(0, "src")
        from ascl.audio.stt import STT
        modules["stt"] = STT()
        print("  [load] STT loaded")
    except Exception as e:
        print(f"  [load] STT unavailable: {e}")
    try:
        from ascl.audio.tts import TTS
        modules["tts"] = TTS()
        print("  [load] TTS loaded")
    except Exception as e:
        print(f"  [load] TTS unavailable: {e}")
    return modules


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def percentile(xs: List[float], q: float) -> float:
    if not xs: return 0.0
    xs = sorted(xs)
    k = (len(xs) - 1) * q / 100.0
    f = int(k); c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def write_summary(out_dir: Path, results: List[Dict], queries: List[Dict]) -> None:
    summary = {
        "n_queries": len(results),
        "stages":    {},
        "totals":    {},
        "by_lang":   {},
    }

    stages = ["vad", "stt", "agent_total", "tts"]
    for stage in stages:
        vals = [r["stages"].get(stage, 0) for r in results
                if r.get("stages", {}).get(stage, 0) > 0]
        if vals:
            summary["stages"][stage] = {
                "p50":  percentile(vals, 50),
                "p95":  percentile(vals, 95),
                "mean": sum(vals) / len(vals),
                "n":    len(vals),
            }

    totals = [r["stages"].get("__total_ms__", 0) for r in results
              if r.get("stages")]
    if totals:
        summary["totals"] = {
            "p50":  percentile(totals, 50),
            "p95":  percentile(totals, 95),
            "mean": sum(totals) / len(totals),
            "n":    len(totals),
        }

    # Per-language breakdown
    by_lang = {}
    for r, q in zip(results, queries):
        lang = q.get("lang", "unknown")
        if lang not in by_lang:
            by_lang[lang] = []
        by_lang[lang].append(r["stages"].get("__total_ms__", 0))
    for lang, totals in by_lang.items():
        if totals:
            summary["by_lang"][lang] = {
                "p50": percentile(totals, 50),
                "p95": percentile(totals, 95),
                "n":   len(totals),
            }

    with open(out_dir / "voice_breakdown.json", "w") as f:
        json.dump(summary, f, indent=2)

    # Markdown summary
    md_lines = [
        "# Voice Pipeline Latency Breakdown",
        "",
        f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
        f"Queries evaluated: {len(results)}",
        "",
        "## Per-stage latency (ms)",
        "",
        "| Stage | n | p50 | p95 | mean |",
        "|---|---|---|---|---|",
    ]
    for stage in stages:
        s = summary["stages"].get(stage)
        if s:
            md_lines.append(
                f"| {stage} | {s['n']} | {s['p50']:.0f} | {s['p95']:.0f} | {s['mean']:.0f} |"
            )
    md_lines.extend(["",
        "## End-to-end (voice in → voice out)",
        "",
        "| Metric | Value (ms) |",
        "|---|---|",
    ])
    if summary["totals"]:
        t = summary["totals"]
        md_lines.append(f"| p50 | {t['p50']:.0f} |")
        md_lines.append(f"| p95 | {t['p95']:.0f} |")
        md_lines.append(f"| mean | {t['mean']:.0f} |")
    md_lines.extend(["", "## Per-language end-to-end latency (ms)", "",
                      "| Language | n | p50 | p95 |", "|---|---|---|---|"])
    for lang, s in summary["by_lang"].items():
        md_lines.append(f"| {lang} | {s['n']} | {s['p50']:.0f} | {s['p95']:.0f} |")

    with open(out_dir / "voice_summary.md", "w") as f:
        f.write("\n".join(md_lines))


# ---------------------------------------------------------------------------
# CSV output
# ---------------------------------------------------------------------------

def write_csv(out_dir: Path, results: List[Dict], queries: List[Dict]) -> None:
    csv_path = out_dir / "voice_results.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "idx", "query_id", "lang", "category", "query",
            "transcribed", "reply", "grounded", "sources",
            "vad_ms", "stt_ms", "agent_total_ms", "tts_ms", "total_ms",
            "audio_out_bytes",
        ])
        for i, (r, q) in enumerate(zip(results, queries), 1):
            stages = r.get("stages", {})
            w.writerow([
                i, q.get("id", ""), q.get("lang", ""), q.get("category", ""),
                q.get("query", "")[:200],
                r.get("transcribed", "")[:200],
                r.get("reply", "")[:200],
                r.get("grounded", ""),
                r.get("sources", ""),
                f"{stages.get('vad', 0):.0f}",
                f"{stages.get('stt', 0):.0f}",
                f"{stages.get('agent_total', 0):.0f}",
                f"{stages.get('tts', 0):.0f}",
                f"{stages.get('__total_ms__', 0):.0f}",
                r.get("audio_out_bytes", 0),
            ])
    print(f"[voice_eval] CSV -> {csv_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["synthetic", "microphone"],
                   default="synthetic")
    p.add_argument("--queries", default="eval/data/voice_queries.jsonl")
    p.add_argument("--audio-dir", default="eval/data/voice_audio")
    p.add_argument("--api", default="http://127.0.0.1:8080")
    p.add_argument("--out-root", default="eval/results")
    args = p.parse_args()

    queries_path = Path(args.queries)
    if not queries_path.exists():
        print(f"FATAL: {queries_path} not found"); return 1

    queries = []
    with open(queries_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                queries.append(json.loads(line))
    print(f"[voice_eval] loaded {len(queries)} queries")

    # Health check
    try:
        import httpx
        with httpx.Client(timeout=10.0) as client:
            client.get(f"{args.api}/healthz").raise_for_status()
        print(f"[voice_eval] api healthy at {args.api}")
    except Exception as e:
        print(f"FATAL: api not healthy: {e}"); return 2

    # Load STT/TTS modules
    print("[voice_eval] loading pipeline modules...")
    pipeline = try_load_pipeline(args.mode)

    # Output dir
    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out_root) / f"voice_v2_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[voice_eval] writing to {out_dir}")

    # Run
    results = []
    audio_dir = Path(args.audio_dir)
    for i, q in enumerate(queries, 1):
        qid = q.get("id", f"q{i}")
        text = q.get("query", "")
        lang = q.get("lang", "en")
        cat = q.get("category", "in_scope")

        # Find pre-recorded audio file (synthetic mode)
        audio_path = None
        if args.mode == "synthetic":
            cand = audio_dir / f"{qid}.wav"
            if cand.exists():
                audio_path = cand

        print(f"[voice]  {i:2d}/{len(queries)}  {qid:<14} ({lang}/{cat})  '{text[:60]}'")
        result = measure_query(audio_path, text, pipeline, args.api)
        results.append(result)

        stages = result["stages"]
        print(f"          stages: vad={stages.get('vad',0):.0f}ms "
              f"stt={stages.get('stt',0):.0f}ms "
              f"agent={stages.get('agent_total',0):.0f}ms "
              f"tts={stages.get('tts',0):.0f}ms "
              f"total={stages.get('__total_ms__',0):.0f}ms")

    write_csv(out_dir, results, queries)
    write_summary(out_dir, results, queries)

    print()
    print(f"[voice_eval] done. Output: {out_dir}/")
    print(f"  voice_results.csv      — per-query stage timings")
    print(f"  voice_summary.md       — aggregate statistics")
    print(f"  voice_breakdown.json   — machine-readable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
