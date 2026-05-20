"""Tiny LRU cache with TTL. Stdlib-only.

Used to short-circuit expensive retrieve+generate on frequent queries.
Keys are normalized (lowercased, diacritics stripped for Arabic).
"""
from __future__ import annotations

import time
from collections import OrderedDict
from threading import Lock
from typing import Optional, Tuple


class FAQCache:
    def __init__(self, max_size: int = 256, ttl_seconds: int = 3600) -> None:
        self._data: "OrderedDict[str, Tuple[float, str]]" = OrderedDict()
        self._max = max_size
        self._ttl = ttl_seconds
        self._lock = Lock()

    def get(self, key: str) -> Optional[str]:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            ts, value = entry
            if time.time() - ts > self._ttl:
                self._data.pop(key, None)
                return None
            self._data.move_to_end(key)
            return value

    def put(self, key: str, value: str) -> None:
        with self._lock:
            self._data[key] = (time.time(), value)
            self._data.move_to_end(key)
            while len(self._data) > self._max:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)
