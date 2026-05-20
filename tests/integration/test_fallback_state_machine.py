"""Verify the 3-strike fallback logic transitions correctly.

Uses stubs for mic / STT / TTS so no hardware is required.
"""
from __future__ import annotations

import asyncio
from typing import List

import numpy as np
import pytest


class _StubMic:
    def __init__(self, utterances: List[np.ndarray]):
        self._u = list(utterances)
    async def start(self): pass
    async def stop(self): pass
    async def utterances(self):
        for u in self._u:
            yield u


class _StubSTT:
    def __init__(self, results):
        self._r = list(results)
    async def transcribe(self, audio):
        from ascl.core.types import Language
        if not self._r:
            return "", Language.UNKNOWN, 0.0
        return self._r.pop(0)


class _StubTTS:
    async def synthesize(self, text, lang):
        return b""


class _StubSpeaker:
    async def start(self): pass
    async def stop(self): pass
    async def play_pcm(self, pcm): pass
    async def wait_drain(self): pass


class _StubAgent:
    async def answer(self, session, text, language_hint=None):
        from ascl.core.types import AgentAnswer, Language
        return AgentAnswer(text="ok", language=language_hint or Language.EN,
                           grounded=True)


class _StubRobot:
    async def initialize(self): pass
    async def shutdown(self): pass
    async def on_state_change(self, state): pass
    async def set_mute(self, muted): pass
    async def signal_listening(self): pass
    async def signal_speaking(self): pass


class _StubKeyboard:
    def __init__(self):
        self.runs = 0
    async def run(self, session):
        self.runs += 1
        return "quit"


@pytest.mark.asyncio
async def test_three_silent_utterances_trigger_keyboard_fallback(monkeypatch):
    from ascl.controller.voice_loop import VoiceLoop
    from ascl.core.session import SessionStore
    from ascl.core.types import Language, SessionState

    # Three "silent" utterances: Whisper returns empty text.
    stt_results = [
        ("", Language.UNKNOWN, 0.0),
        ("", Language.UNKNOWN, 0.0),
        ("", Language.UNKNOWN, 0.0),
    ]
    dummy_audio = np.zeros(16000, dtype=np.float32)
    mic = _StubMic([dummy_audio, dummy_audio, dummy_audio])

    keyboard = _StubKeyboard()
    sessions = SessionStore()

    loop = VoiceLoop(
        mic=mic,
        speaker=_StubSpeaker(),
        stt=_StubSTT(stt_results),
        tts=_StubTTS(),
        agent=_StubAgent(),
        sessions=sessions,
        keyboard=keyboard,
        robot=_StubRobot(),
    )
    loop._running = True  # skip .start() (would open real mic)

    await loop.run()

    assert keyboard.runs == 1  # fallback ran exactly once
    # After keyboard returned "quit", the loop exits.
    assert loop._running is False


@pytest.mark.asyncio
async def test_successful_transcription_resets_failure_counter(monkeypatch):
    from ascl.controller.voice_loop import VoiceLoop
    from ascl.core.session import SessionStore
    from ascl.core.types import Language, SessionState

    stt_results = [
        ("", Language.UNKNOWN, 0.0),       # strike 1
        ("", Language.UNKNOWN, 0.0),       # strike 2
        ("What is ASCL?", Language.EN, 0.9),  # success -> counter resets
    ]
    a = np.zeros(16000, dtype=np.float32)
    mic = _StubMic([a, a, a])
    keyboard = _StubKeyboard()
    sessions = SessionStore()

    loop = VoiceLoop(
        mic=mic,
        speaker=_StubSpeaker(),
        stt=_StubSTT(stt_results),
        tts=_StubTTS(),
        agent=_StubAgent(),
        sessions=sessions,
        keyboard=keyboard,
        robot=_StubRobot(),
    )
    loop._running = True

    await loop.run()

    # Keyboard fallback must NOT have been triggered.
    assert keyboard.runs == 0
