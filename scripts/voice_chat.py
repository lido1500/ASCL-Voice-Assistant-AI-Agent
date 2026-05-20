#!/usr/bin/env python3
"""Standalone voice test: one-shot speak -> listen -> transcribe -> answer -> speak.
Bypasses the full daemon. Use this to verify voice path end-to-end quickly.

Usage (from the repo root, with venv activated):
    python scripts/voice_chat.py

Controls:
    - Speak your question after the beep.
    - Ctrl+C to exit.
"""
from __future__ import annotations

import asyncio
import sys
import time


def ts(msg: str) -> None:
    print(f"[voice {time.strftime('%H:%M:%S')}] {msg}", flush=True)


async def amain() -> None:
    ts("importing...")
    from ascl.audio.mic import MicStream
    from ascl.audio.speaker import SpeakerSink
    from ascl.audio.stt import get_stt
    from ascl.audio.tts import get_piper_tts
    from ascl.core.language import detect_language
    from ascl.core.prompt import READY_MESSAGE
    from ascl.core.session import SessionStore
    from ascl.core.types import Language
    from ascl.llm.agent import AgentPipeline

    ts("loading STT (Whisper)...")
    t0 = time.time()
    stt = get_stt()
    ts(f"STT ready in {time.time()-t0:.1f}s")

    ts("loading TTS (Piper)...")
    tts = get_piper_tts()

    ts("loading agent (embedder + chroma + Ollama client)...")
    t0 = time.time()
    agent = AgentPipeline()
    sessions = SessionStore()
    session = await sessions.get_or_create(None)
    ts(f"agent ready in {time.time()-t0:.1f}s, chunks="
       f"{agent.retriever.store.count()}")

    ts("opening mic + speaker...")
    mic = MicStream()
    speaker = SpeakerSink()
    await mic.start()
    await speaker.start()

    # Announce readiness via speaker so the user knows when to start talking.
    greeting_pcm = await tts.synthesize(READY_MESSAGE[Language.EN], Language.EN)
    if greeting_pcm:
        await speaker.play_pcm(greeting_pcm)
        await speaker.wait_drain()
    ts("SPOKE GREETING --- speak your question now")

    try:
        async for audio in mic.utterances():
            ts(f"utterance captured: {audio.size} samples "
               f"({audio.size/16000:.2f} s, peak={float(abs(audio).max()):.3f})")

            # Pause mic while we process + speak (prevents self-trigger).
            await mic.stop()

            t0 = time.time()
            text, whisper_lang, prob = await stt.transcribe(audio)
            ts(f"STT: lang={whisper_lang.value} prob={prob:.2f} "
               f"took {time.time()-t0:.1f}s")
            ts(f"STT text: {text!r}")

            if not text.strip():
                ts("empty text --- re-arming mic")
                await mic.start()
                continue

            text_lang = detect_language(text)
            lang = text_lang if text_lang != Language.UNKNOWN else whisper_lang
            if lang == Language.UNKNOWN:
                lang = Language.EN

            t0 = time.time()
            answer = await agent.answer(session, text, language_hint=lang)
            ts(f"LLM answered in {time.time()-t0:.1f}s "
               f"(grounded={answer.grounded} lang={answer.language.value})")
            ts(f"reply: {answer.text[:120]!r}")

            pcm = await tts.synthesize(answer.text, answer.language)
            if pcm:
                await speaker.play_pcm(pcm)
                await speaker.wait_drain()
            ts("reply spoken --- re-arming mic for next question")
            await mic.start()
    except KeyboardInterrupt:
        pass
    finally:
        ts("stopping...")
        try:
            await mic.stop()
        except Exception:
            pass
        try:
            await speaker.stop()
        except Exception:
            pass
        ts("done.")


def main() -> None:
    try:
        asyncio.run(amain())
    except KeyboardInterrupt:
        print("\n[voice] interrupted", flush=True)


if __name__ == "__main__":
    main()
