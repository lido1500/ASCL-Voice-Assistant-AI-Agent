"""The 3-strike state machine voice loop with anti-echo mic muting.

Key design decisions:
  - While the robot is SPEAKING, we STOP the microphone stream entirely.
    This prevents the speaker output from being picked up by the mic,
    which was causing the robot to transcribe its own voice and have
    conversations with itself.
  - After speaking finishes, we add a short settle delay before re-arming
    the mic, then discard any frames that were captured during the pause.
  - This is the standard approach used by Alexa, Google Home, Siri, etc.
"""
from __future__ import annotations

import asyncio
from typing import Optional

import numpy as np

from ..audio.mic import MicStream
from ..audio.speaker import SpeakerSink
from ..audio.stt import WhisperSTT
from ..audio.tts import PiperTTS
from ..core.language import detect_language
from ..core.prompt import (KEYBOARD_FALLBACK_MESSAGE, READY_MESSAGE,
                           STT_RETRY_MESSAGE)
from ..core.session import SessionStore
from ..core.types import Language, Session, SessionState
from ..llm.agent import AgentPipeline
from ..logging_setup import get_logger
from ..robot.adapter import RobotAdapter
from ..settings import get_settings
from .keyboard_fallback import KeyboardFallback

_logger = get_logger(__name__)

MIN_UTTERANCE_CHARS = 2

# Time to wait after TTS finishes before re-arming the mic. Lets the
# speaker physically drain and any room reverb decay.
POST_SPEAK_SETTLE_SEC = 0.5


class VoiceLoop:
    def __init__(
        self,
        mic: MicStream,
        speaker: SpeakerSink,
        stt: WhisperSTT,
        tts: PiperTTS,
        agent: AgentPipeline,
        sessions: SessionStore,
        keyboard: KeyboardFallback,
        robot: RobotAdapter,
    ) -> None:
        self.mic = mic
        self.speaker = speaker
        self.stt = stt
        self.tts = tts
        self.agent = agent
        self.sessions = sessions
        self.keyboard = keyboard
        self.robot = robot
        self.settings = get_settings()
        self._running = False
        self._shutdown_event: Optional[asyncio.Event] = None

    def _get_shutdown_event(self) -> asyncio.Event:
        if self._shutdown_event is None:
            self._shutdown_event = asyncio.Event()
        return self._shutdown_event

    async def _set_state(self, session: Session, state: SessionState) -> None:
        session.state = state
        try:
            await self.robot.on_state_change(state)
        except Exception as e:
            _logger.warning("robot_state_hook_failed", error=str(e))

    async def _speak_with_mic_muted(self, text: str, lang: Language) -> None:
        """Stop the mic, speak the text, drain, settle, then re-arm the mic.

        This is the core anti-echo mechanism: the robot cannot hear itself
        because the mic is physically closed while the speaker plays.
        """
        if not text:
            return

        # 1. Stop the mic BEFORE synthesizing so we don't even hear Piper.
        try:
            await self.mic.stop()
        except Exception as e:
            _logger.warning("mic_mute_failed", error=str(e))

        # 2. Synthesize + play + drain.
        try:
            pcm = await self.tts.synthesize(text, lang)
            if pcm:
                await self.speaker.play_pcm(pcm)
                await self.speaker.wait_drain()
        except Exception as e:
            _logger.error("tts_failed", error=str(e), lang=lang.value)

        # 3. Brief settle --- lets room reverb decay.
        await asyncio.sleep(POST_SPEAK_SETTLE_SEC)

        # 4. Re-arm mic only if we're still supposed to be running.
        if self._running and not self._get_shutdown_event().is_set():
            try:
                await self.mic.start()
            except Exception as e:
                _logger.warning("mic_rearm_failed", error=str(e))

    async def start(self) -> None:
        # First start speaker only, speak the greeting, then start the mic.
        # This prevents the very first greeting from being heard by the mic.
        await self.speaker.start()
        self._running = True
        try:
            pcm = await self.tts.synthesize(READY_MESSAGE[Language.EN],
                                            Language.EN)
            if pcm:
                await self.speaker.play_pcm(pcm)
                await self.speaker.wait_drain()
        except Exception as e:
            _logger.error("greeting_tts_failed", error=str(e))
        await asyncio.sleep(POST_SPEAK_SETTLE_SEC)
        await self.mic.start()

    async def stop(self) -> None:
        self._running = False
        self._get_shutdown_event().set()
        try:
            await self.mic.stop()
        except Exception as e:
            _logger.warning("mic_stop_error", error=str(e))
        try:
            await self.speaker.stop()
        except Exception as e:
            _logger.warning("speaker_stop_error", error=str(e))

    async def run(self) -> None:
        """Main loop. Alternates between voice mode and keyboard fallback."""
        session = await self.sessions.get_or_create(None)
        shutdown = self._get_shutdown_event()

        while self._running and not shutdown.is_set():
            try:
                await self._voice_phase(session)
            except Exception as e:
                _logger.exception("voice_phase_crash", error=str(e))
                await self._set_state(session, SessionState.ERROR)

            if shutdown.is_set() or not self._running:
                break

            if session.state == SessionState.KEYBOARD_FALLBACK:
                result = await self.keyboard.run(session)
                if result == "voice":
                    await self.mic.start()
                    session.reset_stt_failures()
                    continue
                self._running = False
                break

    async def _voice_phase(self, session: Session) -> None:
        await self._set_state(session, SessionState.LISTENING)
        async for utterance in self.mic.utterances():
            if not self._running or self._get_shutdown_event().is_set():
                return
            await self._handle_utterance(session, utterance)
            if session.state == SessionState.KEYBOARD_FALLBACK:
                return
            await self._set_state(session, SessionState.LISTENING)

    async def _handle_utterance(
        self, session: Session, audio: np.ndarray,
    ) -> None:
        await self._set_state(session, SessionState.TRANSCRIBING)
        text, whisper_lang, prob = await self.stt.transcribe(audio)
        _logger.info(
            "stt_result",
            text=text[:120],
            whisper_lang=whisper_lang.value,
            prob=round(prob or 0.0, 3),
            session=session.id,
        )

        if not text or len(text.strip()) < MIN_UTTERANCE_CHARS:
            session.increment_stt_failure()
            await self._handle_stt_failure(session)
            return

        text_lang = detect_language(text)
        lang = text_lang if text_lang != Language.UNKNOWN else whisper_lang
        if lang == Language.UNKNOWN:
            lang = session.preferred_language or Language.EN
        session.reset_stt_failures()

        await self._set_state(session, SessionState.THINKING)
        answer = await self.agent.answer(session, text, language_hint=lang)

        await self._set_state(session, SessionState.SPEAKING)
        # CRITICAL: mute mic while speaking to prevent self-hearing.
        await self._speak_with_mic_muted(answer.text, answer.language)

    async def _handle_stt_failure(self, session: Session) -> None:
        lang = session.preferred_language or Language.EN
        if session.stt_failures >= self.settings.stt_max_retries:
            await self._speak_with_mic_muted(KEYBOARD_FALLBACK_MESSAGE[lang], lang)
            await self._set_state(session, SessionState.KEYBOARD_FALLBACK)
            try:
                await self.mic.stop()
            except Exception as e:
                _logger.warning("mic_stop_on_fallback_failed", error=str(e))
        else:
            await self._speak_with_mic_muted(STT_RETRY_MESSAGE[lang], lang)
