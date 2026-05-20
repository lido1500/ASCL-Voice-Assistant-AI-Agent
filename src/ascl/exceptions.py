"""Central exception hierarchy for the ASCL agent.

All components raise subclasses of AsclError so the top-level loop can
categorize failures (transient vs permanent).
"""
from __future__ import annotations


class AsclError(Exception):
    """Base class for all ASCL agent errors."""


class ConfigurationError(AsclError):
    """Raised on startup when required configuration is missing/invalid."""


class LLMError(AsclError):
    """LLM backend (Ollama) failed or returned an invalid response."""


class RetrievalError(AsclError):
    """Vector store / embedder failed."""


class AudioHardwareError(AsclError):
    """Audio input or output hardware is unavailable."""


class STTError(AudioHardwareError):
    """Speech-to-text component failed."""


class TTSError(AudioHardwareError):
    """Text-to-speech component failed."""


class PiperUnavailable(TTSError):
    """The Piper binary or a voice file is missing / unusable."""
