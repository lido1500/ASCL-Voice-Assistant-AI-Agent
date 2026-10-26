"""Entry point. Wires the API, voice loop, and graceful shutdown.

Run:
    python -m ascl.main

This version prints each startup milestone via plain print() to stdout so
operators can see progress even if logging is misbehaving.
"""
from __future__ import annotations

import asyncio
import signal
import sys
import time
from contextlib import suppress


def _stdout_ts(msg: str) -> None:
    """Unconditional stdout print with timestamp, flushed immediately.
    Exists because structlog/stdlib logging can be silenced by uvicorn."""
    print(f"[ascl {time.strftime('%H:%M:%S')}] {msg}", flush=True)


async def amain() -> None:
    _stdout_ts("startup: importing modules...")
    import uvicorn  # noqa: E402

    from .api.server import create_app  # noqa: E402
    from .controller.keyboard_fallback import KeyboardFallback  # noqa: E402
    from .controller.voice_loop import VoiceLoop  # noqa: E402
    from .core.session import SessionStore  # noqa: E402
    from .exceptions import AsclError  # noqa: E402
    from .llm.agent import AgentPipeline  # noqa: E402
    from .llm.ollama_client import get_ollama_client  # noqa: E402
    from .logging_setup import configure_logging, get_logger  # noqa: E402
    from .robot.null_adapter import NullRobotAdapter  # noqa: E402
    from .settings import get_settings  # noqa: E402

    _stdout_ts("startup: configuring logging...")
    configure_logging()
    log = get_logger("ascl.main")
    settings = get_settings()

    _stdout_ts(f"startup_begin env={settings.env} "
               f"voice={settings.enable_voice_loop} api={settings.enable_api}")
    log.info("startup_begin", env=settings.env)

    # -------- Self-check: Ollama + embedder + chroma ------------------------
    _stdout_ts(f"self_check: pinging Ollama at {settings.ollama_base_url}...")
    ollama = get_ollama_client()
    if not await ollama.ping():
        _stdout_ts(f"FATAL: Ollama unreachable at {settings.ollama_base_url}")
        raise AsclError(f"ollama unreachable at {settings.ollama_base_url}")
    _stdout_ts("self_check: ollama OK")

    _stdout_ts(f"self_check: warming up LLM '{settings.llm_model}'...")
    await ollama.ensure_model_loaded(settings.llm_model)
    _stdout_ts("self_check: LLM warmed up")

    _stdout_ts(f"self_check: loading embedder '{settings.embedding_model}' "
               f"(this can take 10-30 s)...")
    t0 = time.time()
    agent = AgentPipeline()
    _stdout_ts(f"self_check: embedder + chroma ready "
               f"(chunks={agent.retriever.store.count()}, "
               f"took {time.time()-t0:.1f}s)")

    # -------- Build voice loop and API --------------------------------------
    voice = None
    voice_task = None
    sessions = SessionStore()
    stt = None
    tts = None

    # Load STT/TTS singletons whenever the API is enabled so /v1/voice
    # works even when the native voice loop is disabled (chat-voice path).
    if settings.enable_api:
        _stdout_ts("api: loading STT (Whisper) for chat-voice...")
        from .audio.stt import get_stt  # noqa: E402
        stt = get_stt()
        _stdout_ts("api: loading TTS (Piper) for chat-voice...")
        from .audio.tts import get_piper_tts  # noqa: E402
        tts = get_piper_tts()
        # Pre-warm Whisper: the first transcribe() call can take 5-15s on
        # cold start. Run a 1-second silent buffer through it now so the
        # first real browser request doesn't pay that cost.
        _stdout_ts("api: pre-warming Whisper with silent buffer...")
        try:
            import numpy as np  # noqa: E402
            silent = np.zeros(16000, dtype=np.float32)
            await stt.transcribe(silent)
            _stdout_ts("api: Whisper pre-warmed, ready for chat-voice")
        except Exception as _e:
            _stdout_ts(f"api: pre-warm failed (non-fatal): {_e}")

    if settings.enable_voice_loop:
        _stdout_ts("voice: instantiating TTS/STT/mic/speaker...")
        from .audio.mic import MicStream  # noqa: E402
        from .audio.speaker import SpeakerSink  # noqa: E402
        # stt/tts were loaded above for chat-voice; reuse them here
        # to avoid double-instantiating the Whisper / Piper singletons.
        if stt is None:
            from .audio.stt import get_stt  # noqa: E402
            stt = get_stt()
        if tts is None:
            from .audio.tts import get_piper_tts  # noqa: E402
            tts = get_piper_tts()
        mic = MicStream()
        speaker = SpeakerSink()
        keyboard = KeyboardFallback(speaker, tts, agent, sessions)
        robot = NullRobotAdapter()
        await robot.initialize()
        voice = VoiceLoop(mic, speaker, stt, tts, agent, sessions,
                          keyboard, robot)
        _stdout_ts("voice: components ready")

    api_task = None
    server = None
    if settings.enable_api:
        _stdout_ts(f"api: building FastAPI app on "
                   f"{settings.host}:{settings.port}")
        app = create_app(agent, sessions, stt=stt, tts=tts)
        config = uvicorn.Config(
            app, host=settings.host, port=settings.port,
            log_level=settings.log_level.lower(),
            access_log=False, lifespan="off",
        )
        server = uvicorn.Server(config)

    # -------- Signal handling -----------------------------------------------
    stop_event = asyncio.Event()

    def _request_stop(*_) -> None:
        _stdout_ts("signal: shutdown requested")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with suppress(NotImplementedError):
            loop.add_signal_handler(sig, _request_stop)

    # -------- Launch tasks --------------------------------------------------
    if server is not None:
        api_task = asyncio.create_task(server.serve(), name="uvicorn")
        _stdout_ts(f"api: serving on http://{settings.host}:{settings.port}  "
                   f"(kiosk at /kiosk/)")

    if voice is not None:
        async def _run_voice() -> None:
            try:
                _stdout_ts("voice: starting mic and speaker...")
                await voice.start()
                _stdout_ts("voice: LOOP IS LIVE --- say something to the mic")
                await voice.run()
            except Exception as e:
                _stdout_ts(f"voice: CRASHED --- {type(e).__name__}: {e}")
                import traceback
                traceback.print_exc(file=sys.stdout)
        voice_task = asyncio.create_task(_run_voice(), name="voice_loop")

    _stdout_ts("startup_complete --- agent is ready")
    log.info("startup_complete", api=bool(api_task), voice=bool(voice_task))

    # -------- Wait for shutdown ---------------------------------------------
    try:
        await stop_event.wait()
    finally:
        _stdout_ts("shutdown: stopping components...")
        if server is not None:
            server.should_exit = True
        if voice is not None:
            await voice.stop()
            try:
                await voice.robot.shutdown()
            except Exception as e:
                _stdout_ts(f"shutdown: robot hook failed: {e}")
        for t in (api_task, voice_task):
            if t is None:
                continue
            t.cancel()
            with suppress(BaseException):
                await t
        with suppress(Exception):
            await get_ollama_client().aclose()
        _stdout_ts("shutdown_complete")


def main() -> None:
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
