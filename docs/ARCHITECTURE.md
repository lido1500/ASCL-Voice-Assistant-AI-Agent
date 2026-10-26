# Architecture

## Runtime model

One Python 3.8 process, one asyncio event loop (`src/ascl/main.py`). At startup it:

1. Pings Ollama and warms the generator model.
2. Builds the `AgentPipeline` (loads bge-m3 on CUDA, opens ChromaDB, initialises the verifier and privacy classifier).
3. If `ENABLE_API`: loads Whisper (CPU int8) and Piper, pre-warms Whisper, builds the FastAPI app.
4. If `ENABLE_VOICE_LOOP`: builds mic, speaker, keyboard fallback and the `VoiceLoop`, reusing the same STT/TTS instances.
5. Runs `uvicorn.Server.serve()` and `VoiceLoop.run()` as concurrent tasks and waits for SIGINT/SIGTERM.

Blocking work (Whisper, embeddings, Piper subprocesses) runs in executors so the API and the audio loop do not block each other.

```mermaid
flowchart TB
    subgraph IO[Hardware & clients]
        MIC[MicStream + WebRTC VAD]
        SPK[SpeakerSink]
        KB[Keyboard stdin]
        BR[Kiosk browser]
    end
    subgraph APP[ascl process — one asyncio loop]
        VL[VoiceLoop<br/>3-strike FSM]
        API[FastAPI<br/>chat · voice · greeting · source · admin · health]
        AG[AgentPipeline]
        STT[WhisperSTT]
        TTS[PiperTTS + tashkeel]
    end
    subgraph AGT[AgentPipeline]
        P[Privacy classifier] --> C[FAQ cache]
        C --> R[Retriever<br/>bge-m3 · ChromaDB]
        R --> G[Generator<br/>Ollama qwen2.5:7b]
        G --> V[Grounding verifier<br/>τ = 0.85]
    end
    MIC --> VL --> STT
    VL --> TTS --> SPK
    KB --> VL
    BR <--> API
    API --> STT
    API --> TTS
    VL --> AG
    API --> AG
    AG -.-> AGT
    G <--> OL[(Ollama :11434)]
    R <--> CH[(ChromaDB<br/>SQLite ≥ 3.35)]
```

## Request path (AgentPipeline)

1. **Language** — script-based detection overrides Whisper's language tag; the reply always matches the question's language.
2. **Privacy intent** — bilingual rule-based classifier. Private intent → fixed refusal (`privacy_short_circuit`), no retrieval and no cache lookup.
3. **FAQ cache** — normalised query (lower-cased, diacritics stripped) → LRU (256 entries) + 1-hour TTL; a hit returns immediately (`cache_hit`) without retrieval or verification.
4. **Retrieval** — bge-m3 (1024-dim) over ChromaDB, top-k = 6, same-language passages first with explicit cross-language fallback; below `RETRIEVER_MIN_SCORE` the answer is an out-of-scope refusal (`retrieval_below_threshold`).
5. **Tier filter** — passages above the request's tier are removed; `private` passages are never returned.
6. **Generation** — persona prompt (polite ASCL guide, answer only from passages, same language) → Qwen2.5-7B Q4_K_M; Markdown stripped for speech.
7. **Verification** — same model judges entailment and returns verdict, reason, confidence; overrides: refusal short-circuit, incompleteness filter, confidence threshold. Fail-open on judge errors.
8. **Arbitration** — rejected answers become refusals; the decision path is logged and returned.

## Modules

| Package | Responsibility | Key files |
|---|---|---|
| `core` | Types (`Language`, `Session`, `AgentAnswer`), language detection, prompts, sessions — no I/O | `types.py`, `language.py`, `prompt.py`, `session.py` |
| `rag` | Chunking, embeddings, vector store, retrieval, privacy classifier, ingestion | `chunker.py`, `embeddings.py`, `vectorstore.py`, `retriever.py`, `privacy_classifier.py`, `ingest.py` |
| `llm` | Ollama client, pipeline orchestration, verifier v3.1 | `ollama_client.py`, `agent.py`, `verifier.py` |
| `audio` | Mic + VAD, speaker, STT, TTS, Arabic diacritization | `mic.py`, `speaker.py`, `stt.py`, `tts.py`, `tashkeel.py` |
| `controller` | Voice state machine and keyboard fallback | `voice_loop.py`, `keyboard_fallback.py` |
| `api` | FastAPI factory and routers | `server.py`, `routes_*.py`, `schemas.py`, `deps.py` |
| `cache` | FAQ LRU + TTL cache | `faq_cache.py` |
| `robot` | Robot adapter protocol; null adapter by default | `adapter.py`, `null_adapter.py` |

## Voice state machine

States: `IDLE → LISTENING → TRANSCRIBING → THINKING → SPEAKING → IDLE`. Empty or noise transcriptions increment a strike counter; at `STT_MAX_RETRIES` (3) the loop speaks an apology and enters `KEYBOARD_FALLBACK`, where stdin questions are answered until `:voice` re-arms the microphone. The microphone is muted while the robot speaks (anti-echo). State transitions are reported to the robot adapter.

## Kiosk

Static files in `static/kiosk/` served at `/kiosk/`: `index.html` (layout and styles), `app.js` (chat, language switch, source pills, badges, export), `voice.js` (browser recording → 16 kHz WAV → `/v1/voice`, level meter, playback), `greeting.js` (spoken welcome once per session, tap-to-play fallback), `qr.min.js`, logos.

## Design decisions

| Decision | Reason |
|---|---|
| Everything on-device | Privacy of visitor speech and staff data; works without internet |
| Same 7B model as generator and verifier | One model resident in memory; the 3B verifier needed rule-based rescue in 4/51 cases, the 7B in 0/51 |
| Verifier reason-aware overrides | A strict verifier refused 40 % of answerable questions by confusing incomplete with unfaithful |
| Privacy decided before retrieval | Private data never reaches the model's context |
| Whisper on CPU int8 | CTranslate2 on JetPack 5.1.2 has no CUDA build |
| FAQ cache | Visitor questions repeat; warm-cache p50 is 11 ms vs 6.9 s cold |
| Single process, asyncio | Shared models in one memory space; simple deployment as one systemd unit |
