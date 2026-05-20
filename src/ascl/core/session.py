"""Thread-safe session store. In-memory is sufficient; a 1 MB/session
budget covers hundreds of concurrent sessions, far more than a single
robot + a few web clients will need.
"""
from __future__ import annotations

import asyncio
from typing import Dict, Optional

from .types import Session


class SessionStore:
    def __init__(self) -> None:
        self._sessions: Dict[str, Session] = {}
        self._lock: Optional[asyncio.Lock] = None

    def _get_lock(self) -> asyncio.Lock:
        # Lazy init so the lock binds to the running loop, not an
        # accidental default loop at import time.
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    async def get_or_create(self, session_id: Optional[str]) -> Session:
        async with self._get_lock():
            if session_id and session_id in self._sessions:
                return self._sessions[session_id]
            s = Session() if session_id is None else Session(id=session_id)
            self._sessions[s.id] = s
            return s

    async def get(self, session_id: str) -> Optional[Session]:
        async with self._get_lock():
            return self._sessions.get(session_id)

    async def delete(self, session_id: str) -> None:
        async with self._get_lock():
            self._sessions.pop(session_id, None)

    async def all(self) -> Dict[str, Session]:
        async with self._get_lock():
            return dict(self._sessions)
