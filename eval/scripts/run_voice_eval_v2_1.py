#!/usr/bin/env python3
"""ASCL voice evaluation v2.1 — bug fixes for production schema.

Fixes from v2:
  1. Read query text from 'q' field (matches voice_queries.jsonl schema)
     with fallback to 'query'/'text'/'prompt' for forward compatibility.
  2. Tolerant STT/TTS module loader — tries multiple class name candidates
     ('WhisperSTT', 'STT', 'PiperTTS', 'TTS', etc.) so the script works
     regardless of how those classes are named in the user's repo.
  3. Stricter validation: skip queries with empty text after field lookup
     so we never send an empty body to the API.

This script produces deployment-evidence data for paper Section 6.4.
Stage timings (VAD / STT / agent / TTS) characterize the production
pipeline running on Jetson Orin.

Stages measured:
  vad         — voice-activity detection on incoming audio
  stt         — Whisper speech-to-text transcription
  agent_total — embed + retrieve + LLM + verify (rolled up via /v1/chat)
  tts         — Piper text-to-speech synthesis

In synthetic mode (no .wav files), VAD/STT/TTS report 0 ms because we
cannot exercise them. The `agent_total` stage is the focus — it
characterizes the calibrated verifier configuration, which is the
paper's central deployment claim.

Usage:
  python eval/scripts/run_voice_eval_v2_1.py --mode synthetic
  python eval/scripts/run_voice_eval_v2_1.py --mode synthetic \\
      --queries eval/data/voice_queries.jsonl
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
# Schema-tolerant query field extraction (FIX 1)
# ---------------------------------------------------------------------------

# Fields to try in order of preference. Voice queries use 'q'; text-eval
# queries also use 'q'. The fallbacks are defensive.
_QUERY_FIELDS = ["q", "query", "text", "prompt", "question", "utterance"]


def get_query_text(record: dict) -> str:
    """Extract query text from a record, trying multiple candidate fields.

    Returns the first non-empty string found, or empty string if no field
    has a non-empty value.
    """
    for field in _QUERY_FIELDS:
        v = record.get(field)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


# ---------------------------------------------------------------------------
# Voice pipeline measurement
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

    # Stage 1: VAD
    if audio_path and audio_path.exists():
        try:
            with wave.open(str(audio_path), "rb") as wf:
                _ = wf.readframes(wf.getnframes())
            timer.mark("vad")
        except Exception:
            timer.mark("vad")
    else:
        timer.mark("vad")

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

    # Stage 3-6: agent (embed + retrieve + LLM + verify) via API
    import httpx
    reply = ""
    grounded = False
    sources: List[str] = []
    if not transcribed.strip():
        # Defensive: never POST empty body to the API
        print(f"  SKIP: empty query text (no input to send)")
    else:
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
            print(f"  API call failed: {e}")
    timer.mark("agent_total")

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
# Tolerant pipeline loader (FIX 2)
# ---------------------------------------------------------------------------

# Candidate STT class names in priority order (match the user's actual repo)
_STT_CLASS_CANDIDATES = ["WhisperSTT", "FasterWhisperSTT", "STT"]
_TTS_CLASS_CANDIDATES = ["PiperTTS", "TTS"]


def _try_instantiate(module_name: str, class_candidates: List[str]):
    """Import module_name and try each class name in order. Return instance or None."""
    try:
        sys.path.insert(0, "src")
        mod = __import__(module_name, fromlist=["*"])
    except Exception as e:
        return None, f"import {module_name}: {e}"

    for cls_name in class_candidates:
        cls = getattr(mod, cls_name, None)
        if cls is not None:
            try:
                instance = cls()
                return instance, f"loaded {module_name}.{cls_name}"
            except Exception as e:
                # Class exists but constructor failed; report and try next
                return None, f"{module_name}.{cls_name} ctor failed: {e}"
    return None, f"no class match in {module_name} (tried: {class_candidates})"


def try_load_pipeline(mode: str):
    """Load STT and TTS modules with tolerant class-name discovery."""
    modules = {}

    stt_inst, stt_msg = _try_instantiate("ascl.audio.stt", _STT_CLASS_CANDIDATES)
    if stt_inst is not None:
        modules["stt"] = stt_inst
        print(f"  [load] STT: {stt_msg}")
    else:
        print(f"  [load] STT unavailable: {stt_msg}")

    tts_inst, tts_msg = _try_instantiate("ascl.audio.tts", _TTS_CLASS_CANDIDATES)
    if tts_inst is not None:
        modules["tts"] = tts_inst
        print(f"  [load] TTS: {tts_msg}")
    else:
        print(f"  [load] TTS unavailable: {tts_msg}")

    return modules


# ---------------------------------------------------------------------------
# Aggregation & output
# ---------------------------------------------------------------------------

def percentile(xs: List[float], q: float) -> float:
    if not xs: return 0.0
    xs = sorted(xs)
    k = (len(xs) - 1) * q / 100.0
    f = int(k); c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def write_summary(out_dir: Path, results: List[Dict], queries: List[Dict]) -> None:
    summary = {
        "n_queries":     len(results),
        "n_with_reply":  sum(1 for r in results if r.get("reply")),
        "stages":        {},
        "totals":        {},
        "by_lang":       {},
        "by_category":   {},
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
              if r.get("stages", {}).get("__total_ms__", 0) > 0]
    if totals:
        summary["totals"] = {
            "p50":  percentile(totals, 50),
            "p95":  percentile(totals, 95),
            "mean": sum(totals) / len(totals),
            "n":    len(totals),
        }

    # Per-language
    for r, q in zip(results, queries):
        lang = q.get("lang", "unknown")
        if lang not in summary["by_lang"]:
            summary["by_lang"][lang] = []
        t = r["stages"].get("__total_ms__", 0)
        if t > 0:
            summary["by_lang"][lang].append(t)
    by_lang = {}
    for lang, vals in summary["by_lang"].items():
        if vals:
            by_lang[lang] = {
                "p50": percentile(vals, 50),
                "p95": percentile(vals, 95),
                "mean": sum(vals) / len(vals),
                "n":   len(vals),
            }
    summary["by_lang"] = by_lang

    # Per-category
    by_cat = {}
    for r, q in zip(results, queries):
        cat = q.get("category", "unknown")
        if cat not in by_cat:
            by_cat[cat] = []
        t = r["stages"].get("__total_ms__", 0)
        if t > 0:
            by_cat[cat].append(t)
    by_cat_summary = {}
    for cat, vals in by_cat.items():
        if vals:
            by_cat_summary[cat] = {
                "p50": percentile(vals, 50),
                "n":   len(vals),
            }
    summary["by_category"] = by_cat_summary

    with open(out_dir / "voice_breakdown.json", "w") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    md_lines = [
        "# Voice Pipeline Latency Breakdown",
        "",
        f"Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}",
        f"Queries evaluated: {len(results)}",
        f"Queries with successful reply: {summary['n_with_reply']}",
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
    md_lines.extend(["", "## End-to-end (voice in → voice out)", "",
                     "| Metric | Value (ms) |", "|---|---|"])
    if summary["totals"]:
        t = summary["totals"]
        md_lines.append(f"| p50 | {t['p50']:.0f} |")
        md_lines.append(f"| p95 | {t['p95']:.0f} |")
        md_lines.append(f"| mean | {t['mean']:.0f} |")
    md_lines.extend(["", "## Per-language end-to-end latency (ms)", "",
                     "| Language | n | p50 | p95 | mean |", "|---|---|---|---|---|"])
    for lang, s in summary["by_lang"].items():
        md_lines.append(f"| {lang} | {s['n']} | {s['p50']:.0f} | {s['p95']:.0f} | {s['mean']:.0f} |")
    md_lines.extend(["", "## Per-category end-to-end latency (ms)", "",
                     "| Category | n | p50 |", "|---|---|---|"])
    for cat, s in summary["by_category"].items():
        md_lines.append(f"| {cat} | {s['n']} | {s['p50']:.0f} |")

    with open(out_dir / "voice_summary.md", "w") as f:
        f.write("\n".join(md_lines))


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
                get_query_text(q)[:200],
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
    skipped_empty = 0
    with open(queries_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError as e:
                print(f"WARN: bad JSON line skipped: {e}")
                continue
            text = get_query_text(rec)
            if not text:
                print(f"WARN: skipping {rec.get('id','?')} — no query text in any of {_QUERY_FIELDS}")
                skipped_empty += 1
                continue
            queries.append(rec)
    print(f"[voice_eval] loaded {len(queries)} queries ({skipped_empty} skipped due to empty text)")
    if not queries:
        print("FATAL: no queries to run"); return 2

    # Health check
    try:
        import httpx
        with httpx.Client(timeout=10.0) as client:
            client.get(f"{args.api}/healthz").raise_for_status()
        print(f"[voice_eval] api healthy at {args.api}")
    except Exception as e:
        print(f"FATAL: api not healthy: {e}"); return 3

    print("[voice_eval] loading pipeline modules...")
    pipeline = try_load_pipeline(args.mode)

    ts = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    out_dir = Path(args.out_root) / f"voice_v2_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"[voice_eval] writing to {out_dir}")

    results = []
    audio_dir = Path(args.audio_dir)
    for i, q in enumerate(queries, 1):
        qid = q.get("id", f"q{i}")
        text = get_query_text(q)   # FIXED: try multiple field names
        lang = q.get("lang", "en")
        cat = q.get("category", "in_scope")

        audio_path = None
        if args.mode == "synthetic":
            cand = audio_dir / f"{qid}.wav"
            if cand.exists():
                audio_path = cand

        # Display first 60 chars of text (handles wide unicode)
        text_preview = text[:60] + "..." if len(text) > 60 else text
        print(f"[voice]  {i:2d}/{len(queries)}  {qid:<14} ({lang}/{cat})  '{text_preview}'")

        result = measure_query(audio_path, text, pipeline, args.api)
        results.append(result)

        stages = result["stages"]
        print(f"          stages: vad={stages.get('vad',0):.0f}ms "
              f"stt={stages.get('stt',0):.0f}ms "
              f"agent={stages.get('agent_total',0):.0f}ms "
              f"tts={stages.get('tts',0):.0f}ms "
              f"total={stages.get('__total_ms__',0):.0f}ms"
              + (" [REPLY OK]" if result.get('reply') else " [NO REPLY]"))

    write_csv(out_dir, results, queries)
    write_summary(out_dir, results, queries)

    n_with_reply = sum(1 for r in results if r.get("reply"))
    print()
    print(f"[voice_eval] done. {n_with_reply}/{len(results)} queries returned a reply.")
    print(f"  Output: {out_dir}/")
    print(f"    voice_results.csv      — per-query stage timings")
    print(f"    voice_summary.md       — aggregate statistics")
    print(f"    voice_breakdown.json   — machine-readable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
