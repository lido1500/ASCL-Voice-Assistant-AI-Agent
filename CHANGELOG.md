# Changelog

All notable changes to this project are documented here. Versions follow
[Semantic Versioning](https://semver.org/).

## 1.1.0 — 2026-10-26 — Deployed system

The exact code running on the ASCL Jetson (last code change 2026-05-04),
published with full documentation. Application code under `src/`, `static/`
and `data/` is byte-identical to the device.

### Added
- `POST /v1/voice` — browser-microphone round trip: WAV upload → Whisper →
  agent → Piper → text + base64 WAV (`api/routes_voice.py`).
- `GET /v1/voice/healthz` — reports whether STT, TTS, agent and sessions are
  wired into the running app.
- `GET /v1/greeting?lang=ar|en` — spoken bilingual welcome for the kiosk.
- `GET /v1/source/{name}` — knowledge-base source preview for citation pills,
  restricted to `KNOWLEDGE_DIR` (`api/routes_source.py`).
- `GET /` redirects to `/kiosk/`; `GET /info` service summary.
- Kiosk UI v3: browser voice (`voice.js`) with level meter, spoken greeting
  (`greeting.js`), QR code, ASCL and PSU logos, decision-path and latency
  badges, export chat.
- STT/TTS are loaded whenever the API is enabled, so browser voice works with
  the native voice loop disabled (kiosk mode); Whisper is pre-warmed at start.
- `ChatResponse` exposes `decision_path`, `latency_ms`, `cache_hit`.
- `start_manual.sh` (frees port 8080, then starts) and
  `scripts/apply_content_fixes.sh` (Arabic terminology sweep).
- `ops/`: `ascl_save_final.sh` (private + clean release archives with secret
  scan and checksums), `find_ascl_on_jetson.sh`, `jetson_capabilities.sh`.
- Documentation set under `docs/`, Arabic guide, Word manuals, CITATION.cff,
  SECURITY.md, CONTRIBUTING.md, CI workflow, issue/PR templates.
- Power (`power.log`) and agent logs for the evaluation runs.

### Changed
- `.env.example` now carries the deployed configuration (Qwen2.5-7B generator
  and verifier at τ = 0.85, Whisper CPU int8, numeric audio indices, kiosk
  mode).
- `scripts/ollama_pull_models.sh` pulls the models actually used
  (`qwen2.5:7b-instruct-q4_K_M`, `qwen2.5:3b`); Aya is opt-in.
- `ChatRequest.message` limit raised to 4000 characters.

### Removed
- `patent/` drafts, `PROJECT_STRUCTURE.txt` (stale listing), `clean_root.sh`,
  stray `gitignore` file. They remain available on branch `paper-v1.0.0`.

## 1.0.0-paper — 2026-05-20

Code that produced the numbers reported in the paper (frozen on branch `paper-v1.0.0`).

### 1.0.0 — Initial deliverable (history)

### Added
- Full module tree under `src/ascl/` with `__init__.py` for every package.
- Central exception hierarchy (`ascl.exceptions`).
- FastAPI app factory with `/healthz`, `/livez`, `/v1/chat`, `/admin/ingest`,
  `/admin/reindex`, `/kiosk/*`.
- Keyboard fallback (`controller/keyboard_fallback.py`) wired into the
  voice loop's 3-strike state machine.
- Robot adapter protocol (`robot/adapter.py`) with a `NullRobotAdapter`
  default.
- Arabic diacritization stage (`audio/tashkeel.py`) applied before Piper
  TTS, gracefully degrading if `mishkal` is unavailable.
- Script-based language detector that overrides Whisper's unreliable
  language tag on the transcribed text.
- FAQ hot-path cache (`cache/faq_cache.py`).
- Systemd unit with path-placeholder substitution performed by the
  installer.
- `scripts/install_jetson.sh` one-shot bootstrap.
- `scripts/compile_sqlite.sh` for ChromaDB's SQLite >= 3.35 requirement.
- `scripts/download_piper_voices.sh` for `ar_JO-kareem-medium` and
  `en_US-lessac-medium`.
- `scripts/ollama_pull_models.sh` pulls `qwen3:8b` and `gemma4:e4b`.
- `scripts/benchmark_llm.py` for empirical model selection on Jetson.
- `scripts/test_subsystems.sh` post-install smoke test.
- Minimal kiosk UI under `static/kiosk/`.
- Integration tests: retrieval quality, agent grounding, 3-strike
  fallback state machine.
- Unit tests: language detection, tashkeel, chunker, FAQ cache.

### Fixed
- `tests/integration/test_agent_grounding.py` — replaced a fragile
  tuple-expression `monkeypatch` pattern with a clean subclass-based
  test helper, and added a cache-hit assertion.
- `requirements.txt` — pinned `posthog<4` to prevent transitive
  upgrades that would require Python 3.9+ on a Python 3.8 runtime.
- `audio/mic.py` — async `Queue`/`Lock` creation moved inside
  coroutines so they bind to the running loop, not an accidental
  default loop at import time.
- `controller/voice_loop.py` — explicit shutdown event and clean
  re-arm path after keyboard-fallback `:voice` command.
- `api/routes_chat.py` — router is now produced by a factory
  (`make_chat_router(agent, sessions)`), eliminating the previous
  module-level `router` variable that would have captured uninitialized
  globals.
- `systemd/ascl-voice-agent.service` — dropped `WatchdogSec` (would
  require `sd_notify` integration) in favor of `Restart=on-failure`
  plus `TimeoutStartSec=120`.
