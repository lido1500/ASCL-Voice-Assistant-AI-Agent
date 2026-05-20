#!/usr/bin/env bash
set -euo pipefail

echo ">> Pulling primary LLM (Qwen3-8B)"
ollama pull qwen3:8b

echo ">> Pulling latency-fallback LLM (Gemma 4 E4B)"
ollama pull gemma4:e4b

# Optional: Arabic-quality maximum (CC-BY-NC, research/university use only)
# Uncomment after confirming license fit.
# echo ">> Pulling Aya Expanse 8B (non-commercial)"
# ollama pull aya-expanse:8b

echo ">> Ollama model list:"
ollama list
