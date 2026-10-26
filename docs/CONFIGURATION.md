# Configuration

All configuration comes from environment variables, normally set in `.env` (loaded by `run_ascl.sh` and by the systemd unit's `EnvironmentFile`). Most are declared in `src/ascl/settings.py`; a few are read directly from the environment by the verifier, privacy classifier and agent (marked *env-only*).

The **Deployed** column is what `.env.example` sets and what runs on the lab Jetson. Where it differs from the code default, the code default is shown in brackets.

## General

| Variable | Deployed | Purpose |
|---|---|---|
| `ASCL_ENV` | `production` | Environment label for logs |
| `ASCL_LOG_LEVEL` | `INFO` | Log level |
| `ASCL_HOST` | `0.0.0.0` | API bind address |
| `ASCL_PORT` | `8080` | API port |
| `ASCL_ADMIN_TOKEN` | *(secret)* | Required in the `X-Admin-Token` header for `/admin/*` |

## Language model

| Variable | Deployed | Purpose |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Ollama endpoint |
| `LLM_MODEL` | `qwen2.5:7b-instruct-q4_K_M` [`qwen3:8b`] | Generator |
| `LLM_FALLBACK_MODEL` | `qwen2.5:3b` [`gemma4:e4b`] | Fallback model name |
| `LLM_TEMPERATURE` | `0.2` | Sampling temperature |
| `LLM_NUM_PREDICT` | `512` | Max new tokens |
| `LLM_REQUEST_TIMEOUT` | `60` | Seconds |
| `LLM_STREAM` | `true` | Stream tokens from Ollama |

## Calibrated grounding verifier

| Variable | Deployed | Purpose |
|---|---|---|
| `USE_VERIFIER` *(env-only)* | `true` | Enable verification |
| `VERIFIER_MODEL` *(env-only)* | `qwen2.5:7b-instruct-q4_K_M` [`qwen2.5:3b`] | Judge model |
| `VERIFIER_REJECTION_THRESHOLD` *(env-only)* | `0.85` [`0.95`] | Minimum confidence for a rejection to stand |
| `VERIFIER_SHORT_CIRCUIT_REFUSAL` *(env-only)* | unset [`true`] | Pass refusals through without judging |
| `VERIFIER_REASON_FILTER_ENABLED` *(env-only)* | unset [`true`] | Override rejections whose reason indicates incompleteness |

The verifier fails open: if the judge call errors or times out, the answer is returned and the decision path records `error`.

## Privacy classifier

| Variable | Deployed | Purpose |
|---|---|---|
| `USE_PRIVACY` *(env-only)* | `true` | Enable the privacy classifier and tier filter |
| `PRIVACY_DEFAULT_TIER` *(env-only)* | `public` | Tier granted to anonymous requests: `public` or `semi_private` |

Tiers in code: `public`, `semi_private` (called *Internal* in the paper), `private`. Private passages are never returned; private-intent questions are refused before retrieval.

## Retrieval

| Variable | Deployed | Purpose |
|---|---|---|
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | 1024-dim multilingual embedder |
| `EMBEDDING_DEVICE` | `cuda` | Embedder device |
| `CHROMA_PATH` | `./data/chroma` | Vector store location |
| `CHROMA_COLLECTION` | `ascl_kb` | Collection name |
| `RETRIEVER_TOP_K` | `6` | Passages per query |
| `RETRIEVER_MIN_SCORE` | `0.35` | Grounding gate (0–1) |
| `KNOWLEDGE_DIR` | `./data/knowledge` | Source markdown (`en/`, `ar/`) |
| `ASCL_DISABLE_CACHE` *(env-only)* | unset [`false`] | Disable the FAQ cache (used in evaluation) |

## Speech

| Variable | Deployed | Purpose |
|---|---|---|
| `WHISPER_MODEL` | `small` | faster-whisper model |
| `WHISPER_DEVICE` | `cpu` [`cuda`] | CTranslate2 on JetPack 5.1.2 has no CUDA build |
| `WHISPER_COMPUTE_TYPE` | `int8` [`int8_float16`] | Quantization |
| `WHISPER_BEAM_SIZE` | `5` | Beam size |
| `PIPER_BIN` | `/opt/piper/piper` | Piper binary |
| `PIPER_VOICES_DIR` | `/opt/piper/voices` | Voice models |
| `TTS_VOICE_AR` | `ar_JO-kareem-medium` | Arabic voice |
| `TTS_VOICE_EN` | `en_US-lessac-medium` | English voice |
| `TTS_ENABLE_TASHKEEL` | `true` | Arabic diacritization before TTS (mishkal) |
| `TTS_SAMPLE_RATE` | `22050` | Piper output rate |

## Audio and voice loop

| Variable | Deployed | Purpose |
|---|---|---|
| `MIC_DEVICE` | `0` [`default`] | PortAudio input index |
| `SPEAKER_DEVICE` | `0` [`default`] | PortAudio output index |
| `MIC_SAMPLE_RATE` | `16000` | Capture rate |
| `VAD_AGGRESSIVENESS` | `2` | WebRTC VAD 0–3 |
| `VAD_SILENCE_MS` | `350` | End-of-utterance silence |
| `MAX_UTTERANCE_SEC` | `20` | Max utterance length |
| `STT_MAX_RETRIES` | `3` | Strikes before keyboard fallback |
| `SESSION_HISTORY_TURNS` | `4` | Conversation turns kept per session |

## Feature flags

| Variable | Deployed | Purpose |
|---|---|---|
| `ENABLE_VOICE_LOOP` | `false` [`true`] | Native mic loop (robot voice mode) |
| `ENABLE_API` | `true` | FastAPI server, kiosk and browser voice |

## Platform

| Variable | Deployed | Purpose |
|---|---|---|
| `ANONYMIZED_TELEMETRY`, `CHROMA_TELEMETRY_IMPL` | `False`, `none` | Disable Chroma telemetry (posthog ≥ 4 needs Python 3.9) |
| `LD_LIBRARY_PATH` | `/opt/sqlite/lib:…` | ChromaDB needs SQLite ≥ 3.35 |
| `HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE` | `1` | No network once models are cached |
