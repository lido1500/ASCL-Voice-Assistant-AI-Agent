# Reproducibility

How to re-verify, and if needed re-run, the experiments reported in the paper.

> The exact code that produced the paper's numbers is frozen on branch **`paper-v1.0.0`**. `v1.1.0` adds the kiosk/browser-voice layer, which does not change any reported number (the evaluation drives `/v1/chat`). To reproduce byte-for-byte: `git checkout paper-v1.0.0`.

## What is archived

| Path | Contents |
|---|---|
| `eval/data/eval_queries.jsonl` | 90 labelled text queries (EN + AR; in-scope and out-of-scope) |
| `eval/data/privacy_queries.jsonl` | Privacy-intent queries |
| `eval/data/voice_queries.jsonl` | 20 voice queries |
| `eval/results/<cell>_<timestamp>/` | Per cell: `raw_responses.jsonl`, `results.csv`, `results_judged.csv`, `judge_log.jsonl`, `summary.md`, `power.log` (tegrastats), and `agent.log` for the verifier matrix |
| `eval/results/voice_v2_*_{cold,warm}/` | Voice latency breakdowns |
| `eval/scripts/` | Harness, judge, rescoring, figure scripts, claim checker |
| `paper/figures_v5/` | Final figures |
| `paper/data/paper_data.json` | Machine-readable headline metrics |

## 1. Re-verify the paper's numbers (minutes, no models needed)

```bash
python3 eval/scripts/verify_paper_claims.py      # expect: 40/40 PASSED
```

The script recomputes every numerical claim from the archived CSVs.

| Cell | Result folder | Archived value |
|---|---|---|
| Strict-prompt verifier baseline | `ablation_verifier_20260425-163948` | p50 4,380 ms; over-rejection 40 % |
| Deployed (7B, τ = 0.85) | `ablation_verifier_v3_7b_t085_20260425-193125` | p50 5,182 ms; over-rejection 4 % |
| Voice, cold | `voice_v2_20260426-055641_cold` | p50 6,915 ms; 20/20 |
| Voice, warm | `voice_v2_20260426-055456_warm` | p50 11 ms; 20/20 |

## 2. Re-run the experiments (hours, Jetson required)

Prerequisites: installation per [INSTALLATION.md](INSTALLATION.md), MAXN power mode, and the models:

```bash
WITH_AYA=1 bash scripts/ollama_pull_models.sh   # qwen2.5:7b, qwen2.5:3b, aya-expanse:8b
```

| Phase | Command | Duration (approx.) | Produces |
|---|---|---|---|
| A — backbone comparison | `bash eval/scripts/run_comparison.sh` | 3 h | `qwen7b_*`, `aya8b_*`, `qwen3b_*` |
| B — safety ablation | `bash eval/scripts/run_ablation.sh` and `bash eval/scripts/run_ablation_phase_b.sh` | 50 min | `ablation_baseline/verifier/privacy/both*` |
| B+ — verifier size × threshold | `bash eval/scripts/run_ablation_bplus.sh` | 50 min | `ablation_verifier_v3_{3b_t085,7b_t095,7b_t085}_*` |
| Tables and figures | `python3 eval/scripts/rescore_ablation_bplus_fixed.py` then `python3 eval/scripts/figures_v5.py --out-dir paper/figures_v5` | minutes | Tables, figures |
| Voice | Start `./run_ascl.sh api`, then `python3 eval/scripts/run_voice_eval_v2_1.py --mode synthetic` | 10 min | `voice_v2_*` |

The ablation scripts start and stop the agent themselves with the right environment per cell (`USE_VERIFIER`, `USE_PRIVACY`, `VERIFIER_MODEL`, `VERIFIER_REJECTION_THRESHOLD`) and run the LLM-as-judge (`qwen2.5:3b`). Stop any running agent first (port 8080).

## 3. Expected agreement

Re-runs will not match digit-for-digit. Within ± 2 percentage points (rates) and a few hundred ms (latency) of:

| Cell | Confident hallucination | Over-rejection | p50 latency |
|---|---|---|---|
| No verifier | 4.0 % | 0 % | ≈ 2,807 ms |
| Strict verifier (v1) | 2.0 % | 40 % | ≈ 4,378 ms |
| 3B, τ = 0.95 | 4.0 % | 22 % | ≈ 3,939 ms |
| 3B, τ = 0.85 | 4.0 % | 40 % | ≈ 3,998 ms |
| 7B, τ = 0.95 | 8.0 % | 4 % | ≈ 5,139 ms |
| **7B, τ = 0.85 (deployed)** | **4.0 %** | **4 %** | ≈ 5,178 ms |

Sources of variance: Ollama batching non-determinism even at temperature 0, judge stochasticity, Jetson thermal state. The robust effect is the over-rejection reduction; one- or two-case differences on n = 50 are within sampling noise (the paper reports Wilson intervals).

## Environment of record

Jetson AGX Orin 64 GB, JetPack 5.1.2 (L4T 35.4.1), Ubuntu 20.04, Python 3.8.10, torch 2.0.0+nv23.05, chromadb 0.4.24, faster-whisper 1.0.3, Ollama with `qwen2.5:7b-instruct-q4_K_M`, MAXN. Exact Python packages: `requirements-freeze.txt`.
