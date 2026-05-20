# ASCL AI Assistance Tool — Architecture

Concise operator reference. For the full rationale, see the original design
document. For usage, see `README.md`.

## Runtime

One Python process, one asyncio loop. Two concurrent top-level tasks:

1. `uvicorn.Server.serve()` — FastAPI HTTP surface.
2. `VoiceLoop.run()` — on-device audio orchestrator.

Both share the same `AgentPipeline` (RAG + Ollama) and `SessionStore`.

## Layers

```
        hardware I/O          pure domain / orchestration          persistence
        -----------           ---------------------------          -----------
MicStream + VAD   ---+                                                  Chroma
Speaker queue     ---+---> VoiceLoop --> AgentPipeline --> Ollama  ---> (SQLite
Piper TTS         ---+        |              |                          >= 3.35)
Whisper STT       ---+     state m/c     Retriever
Keyboard stdin   ---->  KeyboardFallback    |
                                         bge-m3
                                          |
FastAPI routes   ---->  AgentPipeline     |
                          |               |
RobotAdapter (null)  <----+               |
```

### `core/`
Pure domain — types (`Language`, `Session`, `AgentAnswer`), script-based
language detector, system prompt builder. Zero I/O.

### `rag/`
Embeddings (bge-m3, GPU), chunker (language-aware), vectorstore (ChromaDB),
retriever (with confidence gate), ingestion pipeline.

### `llm/`
Async streaming HTTP client for Ollama. `AgentPipeline` composes
FAQ-cache -> retriever -> prompt -> LLM -> AgentAnswer.

### `audio/`
`MicStream` — sounddevice + WebRTC-VAD utterance segmentation.
`SpeakerSink` — async queued playback with 20 ms fade-in.
`WhisperSTT` — faster-whisper on GPU, INT8-float16, executor-dispatched.
`PiperTTS` — subprocess invocation of the Piper binary per utterance.
`tashkeel` — mishkal-based Arabic diacritization preprocessor.

### `controller/`
`VoiceLoop` — the 3-strike state machine. States: IDLE, LISTENING,
TRANSCRIBING, THINKING, SPEAKING, KEYBOARD_FALLBACK, ERROR. Transitions
are reported to the robot adapter.
`KeyboardFallback` — stdin-driven alternative session with `:voice` and
`:quit` commands.

### `api/`
FastAPI app factory + three routers (chat, admin, health). Admin is
protected by `X-Admin-Token`.

### `cache/`
Tiny LRU+TTL FAQ cache keyed on normalized (lowercased, diacritics
stripped) query text.

### `robot/`
`RobotAdapter` protocol + `NullRobotAdapter` default. Swap with your
concrete adapter when wiring robot SDK.

## Latency budget (target)

| Stage | Target on Orin MAX-N |
| --- | --- |
| VAD segmentation tail | ~350 ms |
| Whisper (small, int8-fp16, 3 s) | < 500 ms |
| Retriever (top-k=6) | < 50 ms |
| LLM (Qwen3-8B Q4, 200 tokens) | < 4 s non-streaming, < 1 s first-token streaming |
| Piper TTS (per 20-char sentence) | < 250 ms |
| Cached FAQ round-trip | < 500 ms total |

## Dependencies (runtime)

- Ollama service (systemd) with `qwen3:8b` + `gemma4:e4b` pulled.
- `/opt/sqlite/lib` on `LD_LIBRARY_PATH` (SQLite >= 3.35, built by
  `scripts/compile_sqlite.sh`).
- `/opt/piper/piper` + voices under `/opt/piper/voices`.
- The systemd unit pulls all of the above through environment variables.
