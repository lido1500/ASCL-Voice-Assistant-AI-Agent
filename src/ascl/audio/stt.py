"""faster-whisper wrapper. Single-pass transcription with safe silence handling.

Design choice for Jetson CPU deployment:
  - Uses Whisper `base` model (~140 MB) for ~2-3 s latency per utterance.
  - Trusts Whisper's built-in language auto-detect.
  - Rejects low-energy audio early to avoid hallucination AND the
    `max() arg is an empty sequence` bug in faster-whisper 1.0.3.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Optional, Tuple

import numpy as np
from faster_whisper import WhisperModel

from ..core.types import Language
from ..exceptions import STTError
from ..logging_setup import get_logger
from ..settings import get_settings

# --- ascl-voice-polish: safe peak helper for short / empty buffers --------
def _safe_max(arr, default=0.0):
    """Return max(arr) or `default` for empty inputs.

    The native voice loop occasionally yields very short audio buffers
    (< 1 sample) when the mic detects a glitch. Plain `max()` raises
    `ValueError: max() arg is an empty sequence` on those — this helper
    returns 0.0 instead so STT can gracefully report silence.
    """
    try:
        if hasattr(arr, "size") and arr.size == 0:
            return default
        if hasattr(arr, "__len__") and len(arr) == 0:
            return default
        return max(arr) if not hasattr(arr, "max") else float(arr.max())
    except (ValueError, TypeError):
        return default
# --- end ascl-voice-polish ------------------------------------------------


_logger = get_logger(__name__)

# RMS below this = silence; don't even call Whisper.
_MIN_RMS_ENERGY = 0.010
# Peak below this = silence; protects against DC / noise floor hits.
_MIN_PEAK = 0.05


class WhisperSTT:
    def __init__(self) -> None:
        s = get_settings()
        _logger.info("loading_whisper", model=s.whisper_model,
                     device=s.whisper_device, compute=s.whisper_compute_type)
        try:
            self.model = WhisperModel(
                s.whisper_model, device=s.whisper_device,
                compute_type=s.whisper_compute_type,
            )
        except Exception as e:
            _logger.warning("whisper_cuda_failed_trying_cpu", error=str(e))
            self.model = WhisperModel(
                s.whisper_model, device="cpu", compute_type="int8",
            )
        self.beam = s.whisper_beam_size
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stt")
        self._lock: Optional[asyncio.Lock] = None

    def _get_lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    def _transcribe_sync(self, audio: np.ndarray
                         ) -> Tuple[str, Optional[str], float]:
        rms = float(np.sqrt(np.mean(audio ** 2)))
        peak = float(_safe_max(np.abs(audio)))
        if rms < _MIN_RMS_ENERGY or peak < _MIN_PEAK:
            _logger.info("stt_skipped_silence", rms=round(rms, 4),
                         peak=round(peak, 3))
            return "", None, 0.0

        try:
            segments, info = self.model.transcribe(
                audio,
                beam_size=self.beam,
                language=None,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
                temperature=0.0,
                condition_on_previous_text=False,
                no_speech_threshold=0.6,
            )
            seg_list = list(segments)
            parts = [s.text for s in seg_list if s.text]
        except Exception as e:
            _logger.warning("transcribe_failed", error=str(e))
            return "", None, 0.0

        text = " ".join(p.strip() for p in parts).strip()
        lang_code = info.language if info else None
        prob = float(info.language_probability) if info else 0.0
        _logger.info("stt_result_raw", lang=lang_code, prob=round(prob, 2),
                     rms=round(rms, 4), peak=round(peak, 3),
                     text=text[:80])
        return text, lang_code, prob

    async def transcribe(self, audio: np.ndarray
                         ) -> Tuple[str, Language, float]:
        if audio.ndim != 1:
            audio = np.squeeze(audio)
        async with self._get_lock():
            loop = asyncio.get_running_loop()
            try:
                text, lang_code, prob = await loop.run_in_executor(
                    self._pool, self._transcribe_sync, audio,
                )
            except Exception as e:
                raise STTError(f"whisper failed: {e}") from e

        if lang_code == "ar":
            lang = Language.AR
        elif lang_code == "en":
            lang = Language.EN
        else:
            lang = Language.UNKNOWN
        return text, lang, prob


_instance: Optional[WhisperSTT] = None


def get_stt() -> WhisperSTT:
    global _instance
    if _instance is None:
        _instance = WhisperSTT()
    return _instance
