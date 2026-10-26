"""ASCL /v1/voice route — definitive version.

Wires the browser chat-voice flow:

    Browser WAV (16 kHz mono PCM16)  ──►  POST /v1/voice
                                           │
                                           ├──► WhisperSTT.transcribe(np.ndarray)
                                           │       returns: (text, Language, prob)
                                           ├──► AgentPipeline.answer(session, text, language_hint)
                                           │       returns: AgentAnswer
                                           └──► PiperTTS.synthesize(text, lang)
                                                   returns: bytes (raw PCM or WAV)
                                           │
                                           ▼
                                JSON { transcript, reply, audio_b64, ... }

Adds:
  - GET /v1/voice/healthz  →  diagnostic endpoint that tells you whether
                              the singletons were properly wired into the
                              FastAPI app at startup.
"""
from __future__ import annotations

import base64
import io
import time
import uuid
import wave
from typing import Optional

import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ..audio.stt import WhisperSTT
from ..audio.tts import PiperTTS
from ..core.language import detect_language
from ..core.session import SessionStore
from ..core.types import Language
from ..llm.agent import AgentPipeline
from ..logging_setup import get_logger

_logger = get_logger(__name__)

# Piper "medium" voices (kareem-ar, lessac-en) emit 22050 Hz mono int16 PCM.
_TTS_PCM_FALLBACK_SR = 22050


# ----------------------------------------------------------------------------
# Browser → STT helpers
# ----------------------------------------------------------------------------

def _decode_wav_to_float32_mono_16k(buf: bytes) -> np.ndarray:
    """Decode browser-uploaded PCM16 WAV → float32 mono @ 16 kHz."""
    try:
        with wave.open(io.BytesIO(buf), "rb") as w:
            n_channels = w.getnchannels()
            sample_width = w.getsampwidth()
            framerate = w.getframerate()
            n_frames = w.getnframes()
            pcm = w.readframes(n_frames)
    except wave.Error as e:
        raise HTTPException(400, detail=f"invalid WAV: {e}") from e

    if sample_width != 2:
        raise HTTPException(
            400,
            detail=(
                f"unsupported sample width {sample_width * 8}-bit; "
                "expected 16-bit"
            ),
        )

    pcm_arr = np.frombuffer(pcm, dtype=np.int16)
    if n_channels > 1:
        pcm_arr = pcm_arr.reshape(-1, n_channels).mean(axis=1)
    audio = pcm_arr.astype(np.float32) / 32768.0

    target_sr = 16000
    if framerate != target_sr and audio.size > 0:
        ratio = framerate / target_sr
        out_len = int(round(len(audio) / ratio))
        if out_len <= 0:
            return np.zeros(0, dtype=np.float32)
        idx = np.arange(out_len, dtype=np.float32) * ratio
        i0 = np.floor(idx).astype(np.int64)
        i1 = np.minimum(i0 + 1, len(audio) - 1)
        frac = (idx - i0).astype(np.float32)
        audio = (1 - frac) * audio[i0] + frac * audio[i1]

    return audio.astype(np.float32, copy=False)


def _resolve_language_hint(form_value: str, text: str,
                           whisper_lang: Language) -> Language:
    fv = (form_value or "").strip().lower()
    if fv == "en":
        return Language.EN
    if fv == "ar":
        return Language.AR

    # Script-based detection — most reliable signal we have.
    # If the transcript contains ANY Arabic characters, treat it as Arabic.
    # This handles cases where Whisper mis-detects language but transcribes
    # the actual Arabic text correctly.
    if text and _contains_arabic(text):
        return Language.AR

    text_lang = detect_language(text) if text else Language.UNKNOWN
    if text_lang != Language.UNKNOWN:
        return text_lang
    if whisper_lang != Language.UNKNOWN:
        return whisper_lang
    return Language.EN


def _contains_arabic(text: str) -> bool:
    """Return True iff the text contains any character in the Arabic
    Unicode blocks (U+0600..U+06FF, U+0750..U+077F, U+08A0..U+08FF,
    U+FB50..U+FDFF, U+FE70..U+FEFF)."""
    if not text:
        return False
    for ch in text:
        cp = ord(ch)
        if (0x0600 <= cp <= 0x06FF
                or 0x0750 <= cp <= 0x077F
                or 0x08A0 <= cp <= 0x08FF
                or 0xFB50 <= cp <= 0xFDFF
                or 0xFE70 <= cp <= 0xFEFF):
            return True
    return False


def _is_ascii_latin(text: str) -> bool:
    """Return True iff the text is mostly Latin / ASCII (no Arabic script)."""
    if not text:
        return True
    arabic = sum(1 for c in text if _contains_arabic(c))
    return arabic == 0


# ----------------------------------------------------------------------------
# TTS bytes → browser-playable WAV
# ----------------------------------------------------------------------------

def _ensure_wav_for_browser(tts_bytes: bytes) -> bytes:
    """Return WAV bytes the browser <audio> element can play."""
    if not tts_bytes:
        return b""
    if tts_bytes[:4] == b"RIFF":
        return tts_bytes

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(_TTS_PCM_FALLBACK_SR)
        w.writeframes(tts_bytes)
    return buf.getvalue()


# ----------------------------------------------------------------------------
# Router factory
# ----------------------------------------------------------------------------

def make_voice_router(
    agent: AgentPipeline,
    stt: WhisperSTT,
    tts: PiperTTS,
    sessions: SessionStore,
) -> APIRouter:
    """Build the /v1/voice router with the real singletons injected."""
    router = APIRouter(prefix="/v1", tags=["voice"])

    # ----- Greeting endpoint ----------------------------------------------
    @router.get("/greeting")
    async def voice_greeting(lang: str = "en"):
        """Return a TTS-synthesized welcome message for the kiosk.

        Called once when the kiosk loads. Lets visitors hear an audible
        cue that the agent is ready, replacing the on-startup greeting
        the native voice loop used to play through the speaker.
        """
        fv = (lang or "").strip().lower()
        out_lang = Language.AR if fv == "ar" else Language.EN
        text = (
            "أهلاً وسهلاً بكم في معمل الأنظمة الآلية والحوسبة "
            "في جامعة الأمير سلطان. أنا المساعد الذكي. "
            "اسألني عن المعمل ومشاريعه وفريقه."
            if out_lang == Language.AR
            else
            "Welcome to the Automated Systems and Computing Lab at "
            "Prince Sultan University. I am the AI assistant. "
            "Ask me about the lab, its projects, and its team."
        )
        try:
            tts_bytes = await tts.synthesize(text, out_lang)
            wav_bytes = _ensure_wav_for_browser(tts_bytes)
            audio_b64 = (
                base64.b64encode(wav_bytes).decode("ascii")
                if wav_bytes else ""
            )
        except Exception as e:
            _logger.warning("greeting_tts_failed", error=str(e))
            audio_b64 = ""
        return {
            "language": out_lang.value,
            "text": text,
            "audio_b64": audio_b64,
            "audio_mime": "audio/wav",
        }

    # ----- Diagnostic endpoint --------------------------------------------
    @router.get("/voice/healthz")
    async def voice_healthz():
        """Tells you immediately whether chat-voice is correctly wired.

        Returns 200 with the singleton status. If any are None/missing,
        you know the patcher silently failed in main.py.
        """
        return {
            "voice_route": "ready",
            "agent_loaded": agent is not None,
            "agent_class": type(agent).__name__ if agent else None,
            "stt_loaded": stt is not None,
            "stt_class": type(stt).__name__ if stt else None,
            "tts_loaded": tts is not None,
            "tts_class": type(tts).__name__ if tts else None,
            "sessions_loaded": sessions is not None,
        }

    # ----- Main endpoint --------------------------------------------------
    @router.post("/voice")
    async def voice_endpoint(
        audio: UploadFile = File(..., description="16 kHz mono PCM16 WAV"),
        language: str = Form("auto"),
        session_id: Optional[str] = Form(None),
    ):
        t0 = time.perf_counter()
        sid = (session_id or "").strip() or f"voice-{uuid.uuid4().hex[:8]}"

        # 1. Read + bound-check the upload ----------------------------------
        raw = await audio.read()
        if not raw or len(raw) < 200:
            raise HTTPException(400, detail="audio too short")
        if len(raw) > 12 * 1024 * 1024:
            raise HTTPException(413, detail="audio too large (>12 MB)")

        # 2. Decode WAV → float32 mono @ 16 kHz -----------------------------
        try:
            audio_arr = _decode_wav_to_float32_mono_16k(raw)
        except HTTPException:
            raise
        except Exception as e:
            _logger.exception("voice_wav_decode_failed", session=sid)
            raise HTTPException(500, detail=f"WAV decode failed: {e}") from e

        if audio_arr.size < 16000 * 0.4:
            _logger.info("voice_audio_too_short",
                         samples=int(audio_arr.size), session=sid)
            return _empty_response(sid, t0, language)

        _logger.info(
            "voice_request_received",
            bytes=len(raw),
            samples=int(audio_arr.size),
            duration_s=round(audio_arr.size / 16000.0, 2),
            session=sid,
            lang_hint=language,
        )

        # 3. STT ------------------------------------------------------------
        try:
            text, whisper_lang, prob = await stt.transcribe(audio_arr)
        except Exception as e:
            _logger.exception("voice_stt_failed", session=sid)
            raise HTTPException(
                500, detail=f"speech recognition failed: {e}") from e

        text = (text or "").strip()
        if not text:
            _logger.info("voice_silent_or_empty", prob=prob, session=sid)
            return _empty_response(sid, t0, language, fallback_lang=whisper_lang)

        resolved_lang = _resolve_language_hint(language, text, whisper_lang)

        _logger.info(
            "voice_stt_result",
            text=text[:120],
            whisper_lang=whisper_lang.value,
            resolved_lang=resolved_lang.value,
            prob=round(prob or 0.0, 3),
            session=sid,
        )

        # 4. Agent ----------------------------------------------------------
        agent_t0 = time.perf_counter()
        try:
            session = await sessions.get_or_create(sid)
            ans = await agent.answer(session, text, language_hint=resolved_lang)
        except Exception as e:
            _logger.exception("voice_agent_failed", session=sid)
            raise HTTPException(
                500, detail=f"agent error: {e}") from e

        # Language mismatch guard: if the user spoke Arabic but the agent
        # replied in English (or vice versa), retry once with an explicit
        # prefix instruction. This works around occasional LLM language drift.
        reply_text = (ans.text or "").strip()
        if reply_text:
            user_is_ar = (resolved_lang == Language.AR)
            reply_is_ar = _contains_arabic(reply_text)
            if user_is_ar and not reply_is_ar:
                _logger.info("voice_lang_mismatch_retry",
                             expected="ar", got="en", session=sid)
                forced_text = (
                    "أجب باللغة العربية الفصحى فقط. سؤال المستخدم: " + text
                )
                try:
                    ans = await agent.answer(
                        session, forced_text, language_hint=Language.AR)
                except Exception:
                    pass  # keep original reply if retry fails
            elif (not user_is_ar) and reply_is_ar:
                _logger.info("voice_lang_mismatch_retry",
                             expected="en", got="ar", session=sid)
                forced_text = (
                    "Answer in English only. The user's question: " + text
                )
                try:
                    ans = await agent.answer(
                        session, forced_text, language_hint=Language.EN)
                except Exception:
                    pass

        agent_ms = int((time.perf_counter() - agent_t0) * 1000)

        reply = (ans.text or "").strip()
        out_lang = (ans.language
                    if ans.language != Language.UNKNOWN
                    else resolved_lang)
        sources = list(ans.sources or [])
        grounded = bool(ans.grounded)
        cache_hit = bool(getattr(ans, "cache_hit", False))

        decision_path = getattr(ans, "decision_path", None)
        if not decision_path:
            if cache_hit:
                decision_path = "cache_hit"
            elif grounded:
                decision_path = "llm_judged"
            else:
                decision_path = "retrieval_below_threshold"
        elif cache_hit and decision_path != "cache_hit":
            decision_path = "cache_hit"

        # 5. TTS — best-effort ---------------------------------------------
        audio_b64 = ""
        if reply:
            try:
                tts_bytes = await tts.synthesize(reply, out_lang)
                wav_bytes = _ensure_wav_for_browser(tts_bytes)
                if wav_bytes:
                    audio_b64 = base64.b64encode(wav_bytes).decode("ascii")
            except Exception as e:
                _logger.warning("voice_tts_failed",
                                error=str(e), session=sid)

        latency_ms = int((time.perf_counter() - t0) * 1000)
        _logger.info(
            "voice_request_complete",
            latency_ms=latency_ms,
            agent_ms=agent_ms,
            transcript_len=len(text),
            reply_len=len(reply),
            lang=out_lang.value,
            decision_path=decision_path,
            grounded=grounded,
            cache_hit=cache_hit,
            audio_bytes=len(audio_b64) * 3 // 4 if audio_b64 else 0,
            session=sid,
        )

        return {
            "session_id": sid,
            "transcript": text,
            "reply": reply,
            "language": out_lang.value,
            "grounded": grounded,
            "sources": sources,
            "decision_path": decision_path,
            "cache_hit": cache_hit,
            "latency_ms": latency_ms,
            "audio_b64": audio_b64,
            "audio_mime": "audio/wav",
        }

    return router


def _empty_response(sid: str, t0: float, lang_hint: str,
                    fallback_lang: Optional[Language] = None) -> dict:
    fv = (lang_hint or "").strip().lower()
    if fv == "ar":
        out_lang = Language.AR
    elif fv == "en":
        out_lang = Language.EN
    else:
        out_lang = fallback_lang or Language.EN
    return {
        "session_id": sid,
        "transcript": "",
        "reply": "",
        "language": out_lang.value,
        "grounded": False,
        "sources": [],
        "decision_path": "empty",
        "cache_hit": False,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "audio_b64": "",
        "audio_mime": "audio/wav",
    }
