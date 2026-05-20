# ASCL AI Assistance Tool

Bilingual (Arabic + English) voice assistant for the Automated Systems and
Computing Lab (ASCL), Prince Sultan University, Riyadh. Runs fully offline
on NVIDIA Jetson AGX Orin 64GB (JetPack 5.1.2, Ubuntu 20.04, Python 3.8).

## Stack

- LLM: Ollama + `qwen3:8b` (primary), `gemma4:e4b` (fallback)
- Embeddings: `BAAI/bge-m3` on CUDA
- Vector DB: ChromaDB (against locally compiled SQLite >= 3.35)
- STT: `faster-whisper` (small, INT8-float16 on GPU)
- TTS: Piper (`ar_JO-kareem-medium` + `en_US-lessac-medium`) with Arabic
  diacritization via `mishkal`
- API: FastAPI + Uvicorn
- Service: systemd

## Quick start (Jetson)

```bash
sudo bash scripts/install_jetson.sh
cp .env.example .env           # edit ASCL_ADMIN_TOKEN
source .venv/bin/activate
python -m ascl.rag.ingest --clear
python -m ascl.main
```

For production, see `systemd/ascl-voice-agent.service`.

## Layout

- `src/ascl/core` — pure domain (no I/O)
- `src/ascl/rag` — embeddings, chunking, vectorstore, ingestion, retrieval
- `src/ascl/llm` — Ollama client + agent orchestration
- `src/ascl/audio` — mic / speaker / STT / TTS / tashkeel
- `src/ascl/controller` — voice loop + 3-strike keyboard fallback
- `src/ascl/api` — FastAPI routes (chat, health, admin)
- `src/ascl/cache` — FAQ hot-path cache
- `src/ascl/robot` — robot adapter protocol (+ null default)
- `static/kiosk` — minimal browser fallback UI
- `data/knowledge` — bilingual markdown source of truth

## License

Internal use, Prince Sultan University — ASCL.
