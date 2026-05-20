# Reproducibility Guide — ASCL AI Assistance Tool

This document accompanies the public GitHub release of the ASCL AI Assistance
Tool and supports independent verification of the experimental results
reported in the paper.

## What this release contains

| Directory / File | Contents |
|---|---|
| `src/ascl/` | Production source code (Python 3.8) |
| `eval/data/eval_queries.jsonl` | 90-query labeled evaluation set |
| `eval/data/voice_queries.jsonl` | 20-query voice evaluation subset |
| `eval/scripts/` | Evaluation harness, judge, rescore scripts |
| `eval/results/` | Pre-computed experimental results (CSV + JSON) |
| `paper/figures_v5/` | Final paper figures (PDF, IEEE-compliant) |
| `paper/data/paper_data.json` | Machine-readable headline metrics |
| `data/knowledge/{en,ar}/` | Bilingual knowledge base (20 markdown files) |
| `requirements.txt` | Pinned Python dependencies |
| `LICENSE` | MIT license |

## Hardware requirements for reproduction

| Component | Minimum | Recommended |
|---|---|---|
| GPU | NVIDIA Jetson Xavier NX (8GB) | NVIDIA Jetson AGX Orin 64GB |
| RAM | 8 GB | 64 GB |
| Storage | 20 GB free | 100 GB free |
| OS | Ubuntu 20.04 | Ubuntu 20.04 + JetPack 5.1.2 |

For non-Jetson reproduction (e.g., RTX 3090 or 4090 desktop GPU), modify the
PyTorch wheel selection in `requirements.txt` to use the appropriate CUDA
build. Latency results will differ but qualitative conclusions hold.

## Software dependencies (pinned)

Critical version constraints due to ARM64/Jetson compatibility:

```
python==3.8                         # JetPack 5.1.2 system limitation
torch==2.0.0+nv23.05                 # NVIDIA L4T wheel for Jetson
chromadb==0.4.24                     # Compatible with python 3.8
faster-whisper==1.0.3                # CTranslate2-based, INT8 capable
piper-tts==1.0.0                     # Offline ONNX inference
sqlite3>=3.35.0                      # Manually compiled, LD_LIBRARY_PATH
```

We avoid `posthog>=4.0.0` (requires Python ≥ 3.9) and `bangla>0.0.2` (introduces
Python ≥ 3.9 transitive dependencies). Workarounds are pinned in
`requirements.txt`.

## Reproduction workflow

### Step 1 — Environment setup (one-time, ~30 minutes)

```bash
git clone https://github.com/[REPO_PATH]/ascl-voice-agent.git
cd ascl-voice-agent

# Compile SQLite 3.45.2 (required by ChromaDB 0.4.24)
./scripts/compile_sqlite.sh

# Set up Python 3.8 venv
python3.8 -m venv .venv
source activate_agent.sh

# Install Python dependencies (uses NVIDIA L4T PyTorch wheel)
pip install -r requirements.txt

# Pull Ollama models
ollama pull qwen2.5:7b-instruct-q4_K_M
ollama pull qwen2.5:3b
ollama pull aya-expanse:8b   # only needed to reproduce Phase A baseline
```

### Step 2 — Reproduce Phase A baseline (~3 hours)

```bash
./eval/scripts/run_comparison.sh
```

This runs all three LLMs (Qwen-7B, Aya-8B, Qwen-3B) on the 90-query eval set,
applies LLM-as-judge, and produces:
- `eval/results/qwen7b_<TS>/` (and similar for aya8b, qwen3b)
- Each contains `results.csv`, `results_judged.csv`, `summary.md`

### Step 3 — Reproduce Phase B ablation (~50 minutes)

```bash
./eval/scripts/run_ablation.sh           # 4 conditions: baseline / verifier strict / privacy / both
./eval/scripts/run_ablation_phase_b.sh   # 2 cells with relaxed v2 verifier
```

### Step 4 — Reproduce Phase B+ 2D matrix (~50 minutes)

```bash
./eval/scripts/run_ablation_bplus.sh     # 3 NEW cells (3B+t085, 7B+t095, 7B+t085)
```

### Step 5 — Generate the paper tables and figures

```bash
python3 eval/scripts/rescore_ablation_bplus_fixed.py    # corrected directory matching
python3 eval/scripts/figures_v5.py --out-dir paper/figures_v5
```

### Step 6 — Reproduce voice pipeline evaluation (~10 minutes)

```bash
./run_ascl.sh api &     # start the agent
sleep 60                # wait for Qwen-7B to load
python3 eval/scripts/run_voice_eval_v2.py --mode synthetic
python3 eval/scripts/figures_voice.py --out-dir paper/figures_v5
```

## Expected reproduced numbers

After Steps 2-6, your `rescore_ablation_bplus_fixed.py` output should match
within ±2 percentage points of:

| Condition | Confident halluc | Over-rejection | p50 latency |
|---|---|---|---|
| baseline | 4.0% ± 2pp | 0% | 2807ms ± 200ms |
| strict v1 | 2.0% ± 2pp | 40% ± 4pp | 4378ms ± 300ms |
| 3B+t095 | 4.0% ± 2pp | 22% ± 4pp | 3939ms ± 300ms |
| 3B+t085 | 4.0% ± 2pp | 40% ± 4pp | 3998ms ± 300ms |
| 7B+t095 | 8.0% ± 2pp | 4% ± 2pp | 5139ms ± 400ms |
| 7B+t085 ★ | 4.0% ± 2pp | 4% ± 2pp | 5178ms ± 400ms |

Variability comes from:
- LLM stochasticity (even at temperature 0, Ollama's batched inference
  introduces minor non-determinism)
- LLM-as-judge stochasticity (Qwen-3B judge model)
- System thermal state during Jetson runs

## Citation

If you use this code or the deployed methodology in your research, please cite:

```bibtex
@article{elshafai2026calibrated,
  title   = {Calibrated Grounding Verification for Bilingual Edge-Deployed
             Retrieval-Augmented Generation: A Two-Dimensional Pareto Analysis
             on NVIDIA Jetson Orin},
  author  = {El-Shafai, Walid and [co-authors]},
  journal = {Expert Systems with Applications},
  year    = {2026},
  note    = {Under review.}
}
```

## Issues and contact

Report reproduction issues at:
- GitHub Issues: [REPO_URL]/issues
- Email: [contact email]

Patent (Saudi): SA 19434 + the Path C continuation in this work. Code is MIT
licensed; patent claims do not affect academic / non-commercial reproduction.

## Acknowledgments

Funded in part by the Saudi Authority for Research, Development and Innovation
(RDIA) under grant #[GRANT_ID], total SAR 3,308,818.

Hardware donated by [vendor TBC]. Computing resources provided by Prince
Sultan University Office of Research and Innovation.

## Acknowledgment of variability

The numbers in `paper/data/paper_data.json` are the specific run reproduced for
the paper. Independent runs will produce slightly different numbers due to LLM
stochasticity. The qualitative findings (the 2D matrix shape, the Pareto
frontier, the language asymmetry) are robust across runs.

For exact-bit reproducibility, consult `eval/results/<TIMESTAMP>/` directories
which contain the original CSV outputs from the paper run.
