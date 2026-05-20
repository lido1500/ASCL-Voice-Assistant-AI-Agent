"""Pure domain types --- no I/O, safely importable from any module."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional
from uuid import uuid4


class Language(str, Enum):
    AR = "ar"
    EN = "en"
    UNKNOWN = "unknown"


class SessionState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    TRANSCRIBING = "transcribing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    KEYBOARD_FALLBACK = "keyboard_fallback"
    ERROR = "error"


@dataclass
class Message:
    role: str                          # "user" | "assistant" | "system"
    content: str
    language: Language = Language.UNKNOWN


@dataclass
class RetrievedChunk:
    text: str
    source: str
    language: Language
    score: float


@dataclass
class AgentAnswer:
    text: str
    language: Language
    sources: List[str] = field(default_factory=list)
    grounded: bool = True


@dataclass
class Session:
    id: str = field(default_factory=lambda: str(uuid4()))
    state: SessionState = SessionState.IDLE
    stt_failures: int = 0
    history: List[Message] = field(default_factory=list)
    preferred_language: Optional[Language] = None

    def reset_stt_failures(self) -> None:
        self.stt_failures = 0

    def increment_stt_failure(self) -> None:
        self.stt_failures += 1

    def append(self, msg: Message, max_turns: int) -> None:
        self.history.append(msg)
        keep = max(0, max_turns) * 2
        if keep and len(self.history) > keep:
            self.history = self.history[-keep:]
