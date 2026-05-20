"""Piper TTS wrapper.

Piper ships as a binary. We feed text on stdin and read raw PCM on
stdout. Process-per-utterance design: robust, leak-proof, and easy to
cancel.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Optional, Tuple

from ..core.types import Language
from ..exceptions import PiperUnavailable
from ..logging_setup import get_logger
from ..settings import get_settings
from .tashkeel import diacritize

_logger = get_logger(__name__)


class PiperTTS:
    def __init__(self) -> None:
        s = get_settings()
        self.bin = Path(s.piper_bin)
        self.voices_dir = Path(s.piper_voices_dir)
        self.voice_ar = s.tts_voice_ar
        self.voice_en = s.tts_voice_en
        self.enable_tashkeel = s.tts_enable_tashkeel
        self.sample_rate = s.tts_sample_rate
        self._verify()

    def _verify(self) -> None:
        if not self.bin.exists():
            raise PiperUnavailable(f"piper binary not found: {self.bin}")
        if not self.bin.is_file():
            raise PiperUnavailable(f"piper path is not a file: {self.bin}")
        for v in (self.voice_ar, self.voice_en):
            p = self.voices_dir / f"{v}.onnx"
            c = self.voices_dir / f"{v}.onnx.json"
            if not p.exists():
                raise PiperUnavailable(f"voice onnx missing: {p}")
            if not c.exists():
                raise PiperUnavailable(f"voice config missing: {c}")
        _logger.info("piper_ready", bin=str(self.bin),
                     voices=[self.voice_ar, self.voice_en])

    def _voice_paths(self, lang: Language) -> Tuple[Path, Path]:
        name = self.voice_ar if lang == Language.AR else self.voice_en
        return (
            self.voices_dir / f"{name}.onnx",
            self.voices_dir / f"{name}.onnx.json",
        )

    async def synthesize(self, text: str, lang: Language) -> bytes:
        """Return raw PCM s16le bytes at self.sample_rate."""
        if not text or not text.strip():
            return b""

        if lang == Language.AR and self.enable_tashkeel:
            text = diacritize(text)

        onnx, cfg = self._voice_paths(lang)
        cmd = [
            str(self.bin),
            "--model", str(onnx),
            "--config", str(cfg),
            "--output_raw",
            "--sentence_silence", "0.25",
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(text.encode("utf-8")),
                timeout=30.0,
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise PiperUnavailable("piper timed out")

        if proc.returncode != 0:
            err = stderr.decode("utf-8", errors="replace")[:400]
            _logger.error("piper_failed", returncode=proc.returncode,
                          stderr=err)
            raise PiperUnavailable(
                f"piper exit {proc.returncode}: {err}"
            )
        return stdout


_instance: Optional[PiperTTS] = None


def get_piper_tts() -> PiperTTS:
    global _instance
    if _instance is None:
        _instance = PiperTTS()
    return _instance
