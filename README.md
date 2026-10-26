<div align="center">

# ASCL AI Assistance Tool

**An offline, bilingual (Arabic / English) RAG voice assistant with calibrated grounding verification, running entirely on one NVIDIA Jetson AGX Orin.**

Automated Systems & Computing Lab (ASCL) · Prince Sultan University · Riyadh

![Platform](https://img.shields.io/badge/platform-Jetson%20AGX%20Orin%2064GB-76B900)
![JetPack](https://img.shields.io/badge/JetPack-5.1.2-76B900)
![Python](https://img.shields.io/badge/python-3.8-3776AB)
![LLM](https://img.shields.io/badge/LLM-Qwen2.5--7B%20Q4__K__M-6E56CF)
![Offline](https://img.shields.io/badge/runtime-fully%20offline-0F766E)
![License](https://img.shields.io/badge/license-PSU%20internal-lightgrey)

[Quick start](#quick-start) · [Architecture](docs/ARCHITECTURE.md) · [Operations](docs/OPERATIONS.md) · [API](docs/API.md) · [Configuration](docs/CONFIGURATION.md) · [Reproducibility](docs/REPRODUCIBILITY.md) · [دليل عربي](docs/ar/README_AR.md)

</div>

---

## Overview

The ASCL AI Assistance Tool is the visitor guide of the Automated Systems & Computing Lab. Visitors ask about the lab's mission, people, projects and achievements in Arabic or English, by voice or on a touch screen, and get a spoken answer in the same language.

Three requirements shaped the design:

| Requirement | How it is met |
|---|---|
| **Correct** — never invent people, projects or awards | Retrieval-augmented generation over a curated bilingual knowledge base, followed by a **calibrated grounding verifier** that checks every answer against the retrieved passages |
| **Private** — visitor speech and staff data stay in the lab | Everything runs on the Jetson; a **three-tier privacy classifier** decides what may be answered *before* retrieval |
| **Always on** — no dependency on the cloud | All models (LLM, embeddings, speech-to-text, text-to-speech) run locally; no network calls at runtime once models are cached |

The system and its evaluation are published in *Expert Systems with Applications*, vol. 333, 2027 ([doi:10.1016/j.eswa.2026.133857](https://doi.org/10.1016/j.eswa.2026.133857)) — see [Citation](#citation).

## Key results

Measured on the Jetson AGX Orin 64 GB (MAXN). Every number is recomputed from the archived raw data in [`eval/results/`](eval/results) by [`eval/scripts/verify_paper_claims.py`](eval/scripts/verify_paper_claims.py).

| Metric | Strict-prompt baseline | Deployed (7B verifier, τ = 0.85) |
|---|---:|---:|
| Over-rejection (answerable questions refused) | 40.0 % | **4.0 %** |
| User-visible failures (of 50 in-scope queries) | 21 | **4** |
| Median text latency | 4,380 ms | 5,182 ms |
| Confident hallucination | 2.0 % | 4.0 % (one case; within sampling noise at n = 50) |

| Voice pipeline (20 queries) | Cold cache | Warm cache |
|---|---:|---:|
| End-to-end p50 | 6,915 ms | 11 ms |
| Replies delivered | 20 / 20 | 20 / 20 |

With the 7B verifier, 51 / 51 verdicts were decided directly by the model (no override needed); with a 3B verifier, 4 / 51 required a rule-based override.

## Architecture

```mermaid
flowchart LR
    subgraph IN[Input]
        MIC[Headset mic] --> VAD[WebRTC VAD]
        KIOSK[Kiosk browser<br/>/kiosk/]
    end
    VAD --> STT[faster-whisper small<br/>INT8 · CPU]
    KIOSK -- POST /v1/voice --> STT
    KIOSK -- POST /v1/chat --> PRIV
    STT --> PRIV{Privacy<br/>classifier}
    PRIV -- private --> REFUSE[Privacy refusal]
    PRIV -- public / semi_private --> RET[Retriever<br/>bge-m3 + ChromaDB<br/>91 chunks]
    RET --> GEN[Qwen2.5-7B Q4_K_M<br/>via Ollama]
    GEN --> VER[Calibrated grounding verifier<br/>same model · τ = 0.85]
    VER --> ARB[Refusal arbitration]
    REFUSE --> TTS
    ARB --> TTS[Piper TTS<br/>ar_JO-kareem · en_US-lessac]
    TTS --> SPK[Speaker] & KIOSK
```

One Python process runs one asyncio event loop with two concurrent tasks: the FastAPI server (port 8080) and, optionally, the native microphone loop. Both share the same `AgentPipeline`. Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### Calibrated grounding verifier

After generation, the verifier asks the model for a verdict, a written reason and a confidence, then applies three deterministic rules:

1. **Refusal short-circuit** — a refusal is never re-judged.
2. **Incompleteness filter** — a partial but faithful answer is not treated as a fabrication.
3. **Confidence threshold** — a rejection stands only at confidence ≥ τ (0.85 in deployment).

Every verdict is logged with its decision path (`llm_judged`, `rejection_below_threshold`, `rejection_overridden_incomplete`, `refusal_shortcircuit`, …), so each refusal can be audited.

## Quick start

> Target: NVIDIA Jetson AGX Orin, JetPack 5.1.2 (L4T 35.x), Ubuntu 20.04, Python 3.8. Full guide: [docs/INSTALLATION.md](docs/INSTALLATION.md).

```bash
git clone https://github.com/lido1500/ASCL-Voice-Assistant-AI-Agent.git ~/Downloads/ascl-voice-agent
cd ~/Downloads/ascl-voice-agent

bash scripts/install_jetson.sh            # SQLite 3.45, Ollama, Piper + voices, venv, L4T torch, deps, systemd unit
bash scripts/ollama_pull_models.sh        # qwen2.5:7b-instruct-q4_K_M + qwen2.5:3b

cp .env.example .env                      # deployed configuration; set ASCL_ADMIN_TOKEN
source activate_agent.sh
python -m ascl.rag.ingest --clear         # expect 20 files -> 91 chunks

./run_ascl.sh                             # then open http://localhost:8080/kiosk/
```

Ready when the console prints `startup_complete --- agent is ready` (about 20 s).

```bash
curl -s http://127.0.0.1:8080/healthz | python3 -m json.tool
curl -s http://127.0.0.1:8080/v1/voice/healthz
```

## Operating modes

The robot has one microphone, so one mode owns it at a time. Switch with `ENABLE_VOICE_LOOP` in `.env` (see [docs/OPERATIONS.md](docs/OPERATIONS.md)).

| Mode | `.env` | Visitor experience |
|---|---|---|
| **Kiosk** (default) | `ENABLE_VOICE_LOOP=false` | Touch screen at `/kiosk/`: type or tap the mic; spoken welcome; replies spoken by the browser |
| **Robot voice** | `ENABLE_VOICE_LOOP=true` | Hands-free through the headset; mic muted while speaking; after 3 failed hearings the robot falls back to keyboard input |

## Repository layout

```
├── src/ascl/              Application package
│   ├── core/              Domain types, language detection, persona prompt (no I/O)
│   ├── rag/               Chunking, bge-m3 embeddings, ChromaDB store, retriever, privacy classifier, ingest
│   ├── llm/               Ollama client, AgentPipeline, calibrated grounding verifier
│   ├── audio/             Mic + VAD, speaker, Whisper STT, Piper TTS, Arabic diacritization
│   ├── controller/        3-strike voice state machine, keyboard fallback
│   ├── api/               FastAPI app: chat, voice, greeting, sources, admin, health
│   ├── cache/             FAQ LRU + TTL cache
│   └── robot/             Robot adapter protocol (+ null adapter)
├── static/kiosk/          Bilingual kiosk UI (HTML/JS, browser voice, greeting, QR)
├── data/knowledge/        Knowledge base: 10 EN + 10 AR markdown files
├── config/                Logging and voice configuration
├── scripts/               Jetson install, model pull, SQLite build, Piper voices, smoke tests
├── systemd/               Service unit (paths filled in by the installer)
├── eval/                  Evaluation sets, harness, judge, archived results, figure scripts
├── tests/                 Unit and integration tests
├── ops/                   Backup, audit and device-profiling scripts
├── paper/                 Manuscript sources and figures
├── demo/                  Demo narration and show notes
└── docs/                  Documentation (EN), Arabic guide, Word manuals
```

## Documentation

| Document | Contents |
|---|---|
| [INSTALLATION](docs/INSTALLATION.md) | Fresh Jetson setup, models, configuration, first run |
| [OPERATIONS](docs/OPERATIONS.md) | Starting/stopping, modes, startup sequence, boot service, kiosk autostart |
| [CONFIGURATION](docs/CONFIGURATION.md) | Every environment variable and its default |
| [API](docs/API.md) | HTTP endpoints, request/response schemas, examples |
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Components, data flow, concurrency model, design decisions |
| [REPRODUCIBILITY](docs/REPRODUCIBILITY.md) | Re-verifying and re-running the paper's experiments |
| [TROUBLESHOOTING](docs/TROUBLESHOOTING.md) | Known failure modes and fixes |
| [BACKUP_AND_RESTORE](docs/BACKUP_AND_RESTORE.md) | Safe archiving, secret scanning, restore |
| [JETSON_PLATFORM](docs/JETSON_PLATFORM.md) | Hardware capabilities and constraints for future projects |
| [دليل التشغيل بالعربي](docs/ar/README_AR.md) | Arabic quick-start guide |
| [Word manuals](docs/manuals/) | Full operation guide (EN), Arabic guide, Jetson capability reference |

## Versions

| Version | Description |
|---|---|
| `paper-v1.0.0` (branch) | Exact code that produced the numbers in the paper — frozen |
| `v1.1.0` (this release) | Deployed system: adds the kiosk UI, browser voice, spoken greeting and source preview; documentation and operations tooling |

See [CHANGELOG.md](CHANGELOG.md).

## Known limitations

- Live speech recognition is the weakest link (≈30–40 % in live tests) because of headset clipping and Arabic–English code-switching with Whisper-small on CPU; CTranslate2 on this Jetson is built without CUDA.
- The generator, verifier and evaluation judge are all from the Qwen-2.5 family; cross-family validation is future work.
- A new question takes about 7 s at the median; repeated questions are served from the cache in milliseconds.

## Citation

If you use this work, please cite the paper (also available from GitHub's **Cite this repository** button via [CITATION.cff](CITATION.cff)):

> W. El-Shafai, A. T. Azar, M. A. Khalifa, “Reason-aware grounding verification with calibrated rejection thresholds for privacy-aware offline Arabic–English edge RAG voice assistants on NVIDIA Jetson,” *Expert Systems with Applications*, vol. 333, Part B, Art. no. 133857, 2027. doi: [10.1016/j.eswa.2026.133857](https://doi.org/10.1016/j.eswa.2026.133857)

```bibtex
@article{ElShafai2027ReasonAware,
  title   = {Reason-aware grounding verification with calibrated rejection thresholds for privacy-aware offline {Arabic--English} edge {RAG} voice assistants on {NVIDIA Jetson}},
  author  = {El-Shafai, Walid and Azar, Ahmad Taher and Khalifa, M. A.},
  journal = {Expert Systems with Applications},
  volume  = {333},
  pages   = {133857},
  year    = {2027},
  issn    = {0957-4174},
  doi     = {10.1016/j.eswa.2026.133857},
  url     = {https://www.sciencedirect.com/science/article/pii/S095741742602765X}
}
```

## Acknowledgements

Supported by RDIA grant 13382-psu-2023-PSNU-R-3-1-EI. Built on Ollama, Qwen2.5, BAAI/bge-m3, ChromaDB, faster-whisper, Piper, FastAPI and NVIDIA JetPack.

## License

Internal use, Prince Sultan University — ASCL. See [LICENSE](LICENSE). Third-party components keep their own licenses.
