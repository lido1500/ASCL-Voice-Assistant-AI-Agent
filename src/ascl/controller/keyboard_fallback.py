"""Keyboard fallback mode. Reads stdin line by line, runs agent, speaks.

Triggered when the voice loop exceeds STT_MAX_RETRIES. Commands:
    :voice   -> request voice mode (caller can re-arm mic)
    :quit    -> exit the loop cleanly
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from ..audio.speaker import SpeakerSink
from ..audio.tts import PiperTTS
from ..core.language import detect_language
from ..core.session import SessionStore
from ..core.types import Language, Session, SessionState
from ..llm.agent import AgentPipeline
from ..logging_setup import get_logger

_logger = get_logger(__name__)


class KeyboardFallback:
    def __init__(
        self,
        speaker: SpeakerSink,
        tts: PiperTTS,
        agent: AgentPipeline,
        sessions: SessionStore,
    ) -> None:
        self.speaker = speaker
        self.tts = tts
        self.agent = agent
        self.sessions = sessions
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kb")
        self._stop_event: Optional[asyncio.Event] = None
        self._prompt = "ASCL> "

    def _get_stop_event(self) -> asyncio.Event:
        if self._stop_event is None:
            self._stop_event = asyncio.Event()
        return self._stop_event

    async def _readline(self) -> str:
        loop = asyncio.get_running_loop()
        # input() raises EOFError on closed stdin -> caller handles.
        return await loop.run_in_executor(self._pool, input, self._prompt)

    def request_stop(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()

    async def run(self, session: Session) -> str:
        """Run until user types :voice, :quit, or stdin closes.
        Returns one of {"voice", "quit", "eof"}.
        """
        stop = self._get_stop_event()
        stop.clear()
        print("[ASCL] Voice disabled. Type your question. "
              "(commands: :voice  :quit)")
        session.state = SessionState.IDLE

        while not stop.is_set():
            try:
                line = (await self._readline()).strip()
            except EOFError:
                return "eof"
            except KeyboardInterrupt:
                return "quit"
            if not line:
                continue
            if line == ":quit":
                return "quit"
            if line == ":voice":
                session.state = SessionState.IDLE
                session.reset_stt_failures()
                return "voice"

            lang = detect_language(line)
            if lang == Language.UNKNOWN:
                lang = session.preferred_language or Language.EN
            try:
                answer = await self.agent.answer(session, line,
                                                 language_hint=lang)
            except Exception as e:
                _logger.exception("keyboard_agent_failed", error=str(e))
                print("[ASCL] (internal error)")
                continue

            print(f"[ASCL] {answer.text}")
            try:
                pcm = await self.tts.synthesize(answer.text, answer.language)
                if pcm:
                    await self.speaker.play_pcm(pcm)
                    await self.speaker.wait_drain()
            except Exception as e:
                _logger.error("tts_failed_keyboard", error=str(e))

        return "quit"
