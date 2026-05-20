# Changelog

## 1.0.0 — Final deliverable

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
