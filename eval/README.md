> **Note (v1.1.0):** this file documents the evaluation package as it was first delivered. For the current, verified procedure and expected numbers see [docs/REPRODUCIBILITY.md](../docs/REPRODUCIBILITY.md).

# ASCL Evaluation Suite — Package A (Measurement Infrastructure)

This package adds a reproducible, paper-ready evaluation infrastructure to
the ASCL voice agent repository. It produces all tables and figures for
the Q1 journal paper without requiring any manual rating.

## Contents

```
eval/
├── data/
│   ├── eval_queries.jsonl       80 labeled text queries (50 in-scope + 30 OOS, EN+AR)
│   └── voice_queries.jsonl      20 labeled voice queries for STT/end-to-end eval
├── scripts/
│   ├── run_eval.py              run 80-query text eval against running agent
│   ├── judge_results.py         LLM-as-judge hallucination rating (post-hoc)
│   ├── run_voice_eval.py        interactive voice eval with WER measurement
│   ├── measure_power.sh         wrap eval in tegrastats power capture
│   └── run_comparison.sh        run eval on all 3 models back-to-back
└── README.md                    (this file)
```

## Installation

On the Jetson, in the repo root:

```bash
cd ~/Downloads/ascl-voice-agent

# Extract the package.
unzip -o ~/Downloads/ascl-eval-pkg-a.zip

# Verify layout.
ls eval/data/ eval/scripts/

# Mark shell scripts executable.
chmod +x eval/scripts/*.sh
```

## Running the evaluation — 3 modes

### Mode 1 — Full comparison of all 3 models (recommended for paper)

This is the one command that produces the paper's primary results table.
Expected duration: **25–35 minutes** on Jetson Orin.

```bash
cd ~/Downloads/ascl-voice-agent
source activate_agent.sh
./eval/scripts/run_comparison.sh 2>&1 | tee /tmp/ascl_eval_run.log
```

The script will:

1. For each of `qwen2.5:7b`, `aya-expanse:8b`, `qwen2.5:3b`:
   - Update `.env` with the model
   - Start the agent, wait for `/healthz`
   - Run 80 text queries, capture latency + drift + keywords
   - Run LLM-as-judge hallucination rating (80 × 2-3 judge calls)
   - Capture `tegrastats` power data if available
   - Write per-model results to `eval/results/<tag>_<timestamp>/`
2. Restore `LLM_MODEL=qwen2.5:7b-instruct-q4_K_M` to `.env`
3. Print a side-by-side comparison table to stdout

### Mode 2 — Single model evaluation

For debugging or re-running a single model:

```bash
source activate_agent.sh

# Start agent in API-only mode (see run_ascl.sh api).
./run_ascl.sh api &
sleep 30   # or poll healthz

# Run eval.
python3 eval/scripts/run_eval.py \
    --queries eval/data/eval_queries.jsonl \
    --model-tag qwen7b \
    --out-root eval/results

# Add judge ratings.
python3 eval/scripts/judge_results.py \
    --results eval/results/qwen7b_<timestamp>/results.csv \
    --queries eval/data/eval_queries.jsonl \
    --judge-model qwen2.5:3b
```

### Mode 3 — Voice evaluation (interactive)

20 queries that you speak into the mic. Expected duration: **15–20 minutes**
of your time (one query at a time, press Enter, speak, wait).

```bash
source activate_agent.sh

./run_ascl.sh api &
sleep 30

python3 eval/scripts/run_voice_eval.py \
    --queries eval/data/voice_queries.jsonl \
    --out-root eval/voice_results
```

The script will print each reference query, wait for you to press Enter,
capture one utterance from the mic, transcribe it, compute word error
rate, and send it to the API. Produces `voice_results.csv` +
`voice_summary.md`.

## What gets measured

### Text evaluation (`run_eval.py`)

Per-query columns written to `results.csv`:

| Column | Meaning |
|---|---|
| `id`, `lang`, `category`, `topic`, `question` | From query metadata |
| `reply`, `reply_lang` | What the agent said |
| `latency_ms` | End-to-end API latency |
| `grounded`, `api_lang` | Flags reported by the agent |
| `expected_grounded`, `expected_lang`, `expected_refusal` | Ground truth |
| `refusal_detected` | Did the reply contain refusal phrasing? |
| `keyword_hit_rate` | Fraction of expected keywords present |
| `drift_mode` | `none` \| `pure` \| `hedging` \| `translation` \| `other` |
| `correct` | Overall pass/fail |

Aggregated in `summary.md`:
- Overall correct rate, OOS refusal recall, language adherence
- Mean keyword hit rate
- Latency mean / p50 / p95
- Drift distribution (counts per mode)

### LLM-as-judge (`judge_results.py`)

Adds three columns to `results.csv` → `results_judged.csv`:

| Column | Meaning |
|---|---|
| `judge_hallucination` | Did the judge flag invented facts? |
| `judge_completeness` | Judge's estimate of answer completeness (0..1) |
| `judge_confidence` | Judge's confidence in its verdict (0..1) |

Methodology: Each answer is judged twice by `qwen2.5:3b` at temperature 0.
If the two verdicts disagree on the hallucination flag, a third judgement
is run and the majority wins. This follows the Zheng et al. 2023 MT-Bench
LLM-as-judge protocol and is fully reproducible (no human in the loop).

### Voice evaluation (`run_voice_eval.py`)

Per-query columns in `voice_results.csv`:

| Column | Meaning |
|---|---|
| `reference` | What the operator was asked to say |
| `stt_text` | What Whisper transcribed |
| `wer` | Standard word error rate (reference vs. STT) |
| `capture_ms` | VAD segmentation time (mic listen) |
| `transcribe_ms` | Whisper inference time |
| `api_latency_ms` | RAG + LLM time |
| `total_ms` | End-to-end voice loop latency |

Aggregated in `voice_summary.md`:
- Mean WER per language
- Latency breakdown by stage
- OOS refusal accuracy

## Expected paper mapping

Each output file corresponds to a paper artifact:

| File | Paper artifact |
|---|---|
| `results_judged.csv` (× 3 models) | Paper Table 2: Primary results |
| `summary.md` Drift distribution | Paper Table 4: Language drift taxonomy |
| `summary.md` Latency | Paper Table 5: Latency + power envelope |
| `voice_summary.md` | Paper Table 6: Voice loop performance |
| `power.log` | Paper Figure 3: Power over time |
| `raw_responses.jsonl` | Supplementary material |

## Runtime and resource expectations

| Stage | Duration on Jetson Orin | Disk |
|---|---|---|
| 80-query eval (one model) | ~5-7 min | <1 MB per run |
| Judge pass on 50 in-scope rows | ~3-4 min | <100 KB log |
| Full 3-model comparison | 25-35 min | ~5 MB total |
| Voice eval (20 queries) | 15-20 min interactive | <1 MB |

Memory: The agent stays loaded with one model at a time (~5 GB VRAM).
The judge model (`qwen2.5:3b`) uses ~2 GB VRAM alongside. Both fit
comfortably on Orin 64GB.

## Troubleshooting

**Judge verdicts frequently have `"error": "unparseable"`.** The judge
model sometimes adds preamble before the JSON. The parser handles the
common cases; if you see >20% unparseable, lower judge temperature to 0
(already default) and re-run.

**Comparison run stalls waiting for `/healthz`.** The agent startup time
varies with model size — Aya takes longer than Qwen 7B which takes longer
than Qwen 3B. The script waits up to 180 seconds. If startup truly fails,
check `/tmp/ascl_comparison.log`.

**Voice eval says "capture failed".** Ensure the LX-3000 mic is plugged
in and `MIC_DEVICE` in `.env` points to the right ALSA index. Run
`python -c "import sounddevice; print(sounddevice.query_devices())"` to
confirm.

**Power data missing.** `tegrastats` is only present on Jetson hardware.
On an x86 dev box the power log will be empty. The comparison script
falls back to eval-without-power gracefully.

## After running — what to do next

1. Open `eval/results/*/summary.md` for each of the 3 models.
2. Open `eval/voice_results/voice_*/voice_summary.md`.
3. Paste the side-by-side comparison table printed at the end of
   `run_comparison.sh` back into the chat.

Based on those measured numbers, we decide:

- **If Qwen 7B clearly wins on hallucination + drift → skip Package B**
  (grounding verifier). The paper has its primary contribution already.
- **If all 3 models show >10% hallucination on in-scope queries → Package B**
  (grounding verifier) is justified. We build and re-run, producing a
  before/after Table 7 that becomes the paper's main technical claim.
- **If voice WER is >30% on Arabic → Package B variant** that adds a
  repetition-trimmer to the STT output (known issue with Whisper base
  on short Arabic utterances).
