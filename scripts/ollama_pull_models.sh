#!/usr/bin/env bash
# Pull the Ollama models used by the deployed system and the paper.
#
#   qwen2.5:7b-instruct-q4_K_M  primary generator AND calibrated verifier (deployed cell, tau = 0.85)
#   qwen2.5:3b                  3B verifier ablation cells + LLM-as-judge in eval/
#
# Optional (Phase A backbone comparison only):
#   WITH_AYA=1 bash scripts/ollama_pull_models.sh   -> aya-expanse:8b (CC-BY-NC, non-commercial)
set -euo pipefail

echo ">> Primary LLM + deployed verifier: qwen2.5:7b-instruct-q4_K_M (~4.7 GB)"
ollama pull qwen2.5:7b-instruct-q4_K_M

echo ">> Ablation verifier / evaluation judge: qwen2.5:3b (~1.9 GB)"
ollama pull qwen2.5:3b

if [ "${WITH_AYA:-0}" = "1" ]; then
  echo ">> Phase A baseline: aya-expanse:8b (CC-BY-NC — research use only)"
  ollama pull aya-expanse:8b
fi

echo ">> Ollama model list:"
ollama list
