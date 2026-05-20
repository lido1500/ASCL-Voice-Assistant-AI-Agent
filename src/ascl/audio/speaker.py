"""Async speaker sink. Queued playback via ALSA `aplay` subprocess.

Why aplay instead of sounddevice:
  PortAudio opens the device at the exact requested rate. USB mics/speakers
  (e.g. LX-3000) typically only support 44100 and 48000 Hz natively, so
  playing Piper's 22050 Hz PCM through sd.play() fails with
  `Invalid sample rate [PaErrorCode -9997]`.
  `aplay -D plug<device>` uses ALSA's `plug` plugin which transparently
  resamples to whatever the hardware actually supports.

Device selection: SPEAKER_DEVICE in .env can be:
  "default"        -> ALSA default device
  ALSA identifier  -> e.g. "plughw:1,0" (preferred for USB devices),
                      "plughw:0,0", or "default"
  integer string   -> converted to "plughw:N,0" automatically
"""
from __future__ import annotations

import asyncio
import shutil
from typing import Optional

from ..exceptions import AudioHardwareError
from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)


def _resolve_alsa_device(raw: str) -> str:
    """Convert .env SPEAKER_DEVICE value into something aplay can open.
    Always returns a string suitable for `aplay -D <string>`.
    """
    raw = (raw or "").strip()
    if raw == "" or raw.lower() == "default":
        return "default"
    # If user gave an integer, interpret as card number and wrap with plughw.
    try:
        card = int(raw)
        return f"plughw:{card},0"
    except ValueError:
        pass
    # If user already gave an ALSA identifier, keep it as is.
    return raw


class SpeakerSink:
    def __init__(self) -> None:
        s = get_settings()
        self.sr = s.tts_sample_rate
        self.device = _resolve_alsa_device(s.speaker_device)
        self._queue: Optional["asyncio.Queue[Optional[bytes]]"] = None
        self._task: Optional[asyncio.Task] = None
        self._running = False
        self._aplay_path = shutil.which("aplay")

    async def start(self) -> None:
        if self._running:
            return
        if self._aplay_path is None:
            raise AudioHardwareError(
                "aplay binary not found. Install alsa-utils "
                "(`sudo apt install alsa-utils`)."
            )
        self._queue = asyncio.Queue()
        self._running = True
        self._task = asyncio.create_task(self._worker(), name="speaker")
        _logger.info("speaker_started", sr=self.sr, device=self.device,
                     backend="aplay")

    async def stop(self) -> None:
        self._running = False
        if self._queue is not None:
            await self._queue.put(None)
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
            self._task = None
        _logger.info("speaker_stopped")

    async def play_pcm(self, pcm_bytes: bytes) -> None:
        if not self._running or self._queue is None:
            raise AudioHardwareError("speaker not started")
        if not pcm_bytes:
            return
        await self._queue.put(pcm_bytes)

    async def wait_drain(self) -> None:
        if self._queue is not None:
            await self._queue.join()

    async def _play_once(self, pcm_bytes: bytes) -> None:
        """Pipe raw int16 PCM to aplay and wait for completion."""
        proc = await asyncio.create_subprocess_exec(
            self._aplay_path,
            "-q",
            "-t", "raw",
            "-f", "S16_LE",
            "-r", str(self.sr),
            "-c", "1",
            "-D", self.device,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _stdout, stderr = await proc.communicate(pcm_bytes)
        except Exception as e:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            raise AudioHardwareError(f"aplay failed: {e}") from e
        if proc.returncode != 0:
            msg = stderr.decode(errors="replace").strip() if stderr else ""
            raise AudioHardwareError(
                f"aplay exited {proc.returncode}: {msg}"
            )

    async def _worker(self) -> None:
        assert self._queue is not None
        while self._running:
            item = await self._queue.get()
            try:
                if item is None:
                    break
                if len(item) == 0:
                    continue
                await self._play_once(item)
            except Exception as e:
                _logger.error("speaker_play_failed", error=str(e))
            finally:
                self._queue.task_done()
