"""Microphone stream with native-rate capture + in-process resampling.

Why this architecture:
  - PortAudio / sounddevice only opens the device at a rate the hardware
    natively supports. USB mics like the LX-3000 only offer 44100 / 48000 Hz.
  - WebRTC-VAD requires 8/16/32/48 kHz, and Whisper wants 16 kHz.
  - We therefore capture at 48000 Hz and resample to 16000 Hz (clean 3:1
    downsample via scipy polyphase filter) before both VAD and STT see it.

Device selection: MIC_DEVICE in .env can be:
  "default"        -> PortAudio's default input
  integer string   -> device index (e.g. "0" from `sd.query_devices()`)
  name substring   -> matched against device names (e.g. "LifeChat")
"""
from __future__ import annotations

import asyncio
import collections
from typing import AsyncIterator, Optional

import numpy as np
import sounddevice as sd
import webrtcvad
from scipy.signal import resample_poly

from ..exceptions import AudioHardwareError
from ..logging_setup import get_logger
from ..settings import get_settings

_logger = get_logger(__name__)

FRAME_MS = 30              # WebRTC-VAD accepts 10/20/30 ms
TARGET_SR = 16000          # rate Whisper + WebRTC-VAD expect
CAPTURE_SR = 48000         # native hardware rate (clean 3:1 downsample)
RESAMPLE_UP = 1
RESAMPLE_DOWN = CAPTURE_SR // TARGET_SR   # = 3

MIC_GAIN = 5.0
MIC_DC_BLOCK = True


def _resolve_device(raw: str):
    raw = (raw or "").strip()
    if raw == "" or raw.lower() == "default":
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


def _downsample_to_16k(pcm_int16_48k: np.ndarray) -> np.ndarray:
    """Polyphase resample int16 @ 48kHz -> int16 @ 16kHz."""
    if pcm_int16_48k.size == 0:
        return pcm_int16_48k
    # resample_poly needs float input for stable filtering.
    f = pcm_int16_48k.astype(np.float32)
    f = resample_poly(f, RESAMPLE_UP, RESAMPLE_DOWN)
    np.clip(f, -32768.0, 32767.0, out=f)
    return f.astype(np.int16)


def _post_process(pcm_int16_16k: np.ndarray) -> np.ndarray:
    """Convert resampled int16 -> float32 in [-1,1] with gain + DC block."""
    audio = pcm_int16_16k.astype(np.float32) / 32768.0
    if MIC_DC_BLOCK:
        audio = audio - audio.mean()
    audio = audio * MIC_GAIN
    np.clip(audio, -1.0, 1.0, out=audio)
    return audio


class MicStream:
    def __init__(self) -> None:
        s = get_settings()
        self.target_sr = TARGET_SR
        self.capture_sr = CAPTURE_SR
        # 30 ms at capture rate = 1440 samples for 48 kHz
        self.capture_frame_len = int(self.capture_sr * FRAME_MS / 1000)
        # After downsampling 3:1 we get 480 samples @ 16 kHz = 30 ms
        self.vad_frame_len = int(self.target_sr * FRAME_MS / 1000)

        self.vad = webrtcvad.Vad(s.vad_aggressiveness)
        self.silence_frames = max(1, s.vad_silence_ms // FRAME_MS)
        self.max_frames = int(s.max_utterance_sec * 1000 / FRAME_MS)
        self.device = _resolve_device(s.mic_device)
        self._queue: Optional["asyncio.Queue[bytes]"] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._stream: Optional[sd.RawInputStream] = None
        self._running = False

    def _callback(self, indata, frames, time_info, status) -> None:
        if status:
            _logger.warning("mic_status", status=str(status))
        if self._loop is None or self._queue is None:
            return
        data = bytes(indata)
        q = self._queue
        def _enqueue():
            try:
                q.put_nowait(data)
            except asyncio.QueueFull:
                # Drop oldest frame and enqueue the newest. Audio producer
                # must never block; better to drop 30 ms of ancient audio
                # than to stall the VAD loop.
                try:
                    q.get_nowait()
                    q.put_nowait(data)
                except Exception:
                    pass
        try:
            self._loop.call_soon_threadsafe(_enqueue)
        except Exception:
            pass

    async def start(self) -> None:
        if self._running:
            return
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue(maxsize=200)
        try:
            self._stream = sd.RawInputStream(
                samplerate=self.capture_sr,
                blocksize=self.capture_frame_len,
                device=self.device,
                channels=1,
                dtype="int16",
                callback=self._callback,
            )
            self._stream.start()
        except Exception as e:
            raise AudioHardwareError(f"mic_open_failed: {e}") from e
        self._running = True
        _logger.info("mic_started",
                     capture_sr=self.capture_sr, target_sr=self.target_sr,
                     device=repr(self.device), gain=MIC_GAIN)

    async def stop(self) -> None:
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception as e:
                _logger.warning("mic_stop_error", error=str(e))
            self._stream = None
        if self._queue is not None:
            while not self._queue.empty():
                try:
                    self._queue.get_nowait()
                except asyncio.QueueEmpty:
                    break
        _logger.info("mic_stopped")

    async def utterances(self) -> AsyncIterator[np.ndarray]:
        """Yield complete utterances as float32 @ 16kHz with gain applied."""
        if not self._running or self._queue is None:
            return

        in_speech = False
        buf: "collections.deque[np.ndarray]" = collections.deque()
        silence = 0

        while self._running:
            try:
                frame = await asyncio.wait_for(self._queue.get(), timeout=0.5)
            except asyncio.TimeoutError:
                continue

            # Each frame from the callback is capture_frame_len * 2 bytes (int16).
            expected_bytes = self.capture_frame_len * 2
            if len(frame) != expected_bytes:
                continue

            pcm_48k = np.frombuffer(frame, dtype=np.int16)
            pcm_16k = _downsample_to_16k(pcm_48k)
            if pcm_16k.size != self.vad_frame_len:
                # Polyphase can produce off-by-one samples; trim/pad to exact.
                if pcm_16k.size > self.vad_frame_len:
                    pcm_16k = pcm_16k[: self.vad_frame_len]
                else:
                    pcm_16k = np.pad(pcm_16k,
                                     (0, self.vad_frame_len - pcm_16k.size))
            vad_bytes = pcm_16k.tobytes()

            try:
                is_speech = self.vad.is_speech(vad_bytes, self.target_sr)
            except Exception:
                is_speech = False

            if is_speech:
                if not in_speech:
                    in_speech = True
                    silence = 0
                    buf.clear()
                buf.append(pcm_16k)
                silence = 0
                if len(buf) >= self.max_frames:
                    audio = _post_process(np.concatenate(list(buf)))
                    buf.clear()
                    in_speech = False
                    _logger.info("utterance_yielded",
                                 samples=int(audio.size),
                                 duration_s=round(audio.size/self.target_sr, 2),
                                 peak=round(float(abs(audio).max()), 3),
                                 reason="max_length")
                    yield audio
            else:
                if in_speech:
                    silence += 1
                    buf.append(pcm_16k)
                    if silence >= self.silence_frames:
                        audio = _post_process(np.concatenate(list(buf)))
                        buf.clear()
                        in_speech = False
                        silence = 0
                        if audio.size >= self.target_sr // 2:
                            _logger.info("utterance_yielded",
                                         samples=int(audio.size),
                                         duration_s=round(audio.size/self.target_sr, 2),
                                         peak=round(float(abs(audio).max()), 3),
                                         reason="silence")
                            yield audio
                        else:
                            _logger.info("utterance_too_short",
                                         samples=int(audio.size),
                                         duration_s=round(audio.size/self.target_sr, 2))
