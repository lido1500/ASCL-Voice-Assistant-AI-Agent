"""Shared test fixtures."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure src/ is on sys.path when tests are run without installation.
ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# Default env for tests: avoid requiring real hardware/models.
os.environ.setdefault("ASCL_ENV", "development")
os.environ.setdefault("ASCL_ADMIN_TOKEN", "test-token")
os.environ.setdefault("EMBEDDING_DEVICE", "cpu")
os.environ.setdefault("WHISPER_DEVICE", "cpu")
os.environ.setdefault("WHISPER_COMPUTE_TYPE", "int8")
os.environ.setdefault("ENABLE_VOICE_LOOP", "false")
os.environ.setdefault("ENABLE_API", "false")
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
