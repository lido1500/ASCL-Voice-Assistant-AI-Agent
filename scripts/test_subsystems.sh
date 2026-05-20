#!/usr/bin/env bash
# ============================================================================
# Post-install subsystem smoke test for ASCL AI Assistance Tool.
# Exercises LLM, RAG, STT, TTS independently. Run from the repo root after
# scripts/install_jetson.sh has completed and .env has been edited.
# ============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

if [ ! -f .env ]; then
    echo "!! .env is missing. Copy .env.example and edit it first." >&2
    exit 2
fi
if [ ! -d .venv ]; then
    echo "!! .venv missing. Run scripts/install_jetson.sh first." >&2
    exit 2
fi

# shellcheck disable=SC1091
source .venv/bin/activate
export PYTHONPATH="$REPO_ROOT/src"
# Load LD_LIBRARY_PATH from .env if set
# shellcheck disable=SC1091
set -a; source .env; set +a

STAGE=""
pass() { echo "  [OK]  $STAGE"; }
fail() { echo "  [FAIL] $STAGE: $*" >&2; exit 1; }

# ---- 1. Import sanity check -------------------------------------------------
STAGE="imports"
python - <<'PY' || fail "top-level imports failed"
import ascl
from ascl.main import main
from ascl.api.server import create_app
from ascl.llm.agent import AgentPipeline
from ascl.audio.mic import MicStream
from ascl.audio.tts import PiperTTS
from ascl.audio.stt import WhisperSTT
from ascl.controller.voice_loop import VoiceLoop
from ascl.controller.keyboard_fallback import KeyboardFallback
from ascl.robot.adapter import RobotAdapter
from ascl.robot.null_adapter import NullRobotAdapter
print("imports OK")
PY
pass

# ---- 2. Ollama reachable + model loaded ------------------------------------
STAGE="ollama"
python - <<'PY' || fail "Ollama unreachable"
import asyncio, os
from ascl.llm.ollama_client import get_ollama_client
async def go():
    c = get_ollama_client()
    assert await c.ping(), "ollama ping failed"
    r = await c.chat([{"role":"user","content":"Reply with the single word: ready"}])
    assert r.strip(), "empty response"
    print("ollama OK:", r.strip()[:80])
asyncio.run(go())
PY
pass

# ---- 3. RAG: embedder + chroma populated -----------------------------------
STAGE="rag"
python - <<'PY' || fail "RAG retrieval failed"
from ascl.rag.vectorstore import get_vectorstore
from ascl.rag.retriever import Retriever
from ascl.core.types import Language
count = get_vectorstore().count()
assert count > 0, f"chroma is empty (count={count}); run `make ingest`"
r = Retriever()
chunks_en, grounded_en = r.search("What does the lab focus on?", Language.EN)
chunks_ar, grounded_ar = r.search("على ماذا يركز المختبر؟", Language.AR)
assert grounded_en, "English retrieval not grounded"
assert grounded_ar, "Arabic retrieval not grounded"
print(f"rag OK: chunks_en={len(chunks_en)} chunks_ar={len(chunks_ar)}")
PY
pass

# ---- 4. TTS: synthesize and check PCM bytes --------------------------------
STAGE="tts"
python - <<'PY' || fail "TTS synthesis failed"
import asyncio
from ascl.audio.tts import get_piper_tts
from ascl.core.types import Language
async def go():
    tts = get_piper_tts()
    en = await tts.synthesize("ASCL is ready.", Language.EN)
    ar = await tts.synthesize("مرحبا بكم في المختبر.", Language.AR)
    assert len(en) > 1000, f"English PCM too small: {len(en)} bytes"
    assert len(ar) > 1000, f"Arabic PCM too small: {len(ar)} bytes"
    open("/tmp/ascl_en.pcm", "wb").write(en)
    open("/tmp/ascl_ar.pcm", "wb").write(ar)
    print(f"tts OK: en={len(en)}B ar={len(ar)}B")
asyncio.run(go())
PY
echo "     Play via: aplay -f S16_LE -r 22050 -c 1 /tmp/ascl_en.pcm"
echo "              aplay -f S16_LE -r 22050 -c 1 /tmp/ascl_ar.pcm"
pass

# ---- 5. STT: transcribe a prepared WAV (skip if not present) ---------------
STAGE="stt"
if [ -f /tmp/test_en.wav ]; then
python - <<'PY' || fail "STT transcription failed"
import asyncio, soundfile as sf
from ascl.audio.stt import get_stt
async def go():
    audio, sr = sf.read("/tmp/test_en.wav", dtype="float32")
    assert sr == 16000, f"sample rate must be 16000, got {sr}"
    text, lang, prob = await get_stt().transcribe(audio)
    print(f"stt OK: lang={lang.value} prob={prob:.2f} text={text[:80]!r}")
asyncio.run(go())
PY
    pass
else
    echo "     [SKIP] /tmp/test_en.wav not found. Record one with:"
    echo "              arecord -f S16_LE -r 16000 -c 1 -d 5 /tmp/test_en.wav"
fi

# ---- 6. Agent end-to-end (text) --------------------------------------------
STAGE="agent_e2e"
python - <<'PY' || fail "Agent end-to-end failed"
import asyncio
from ascl.llm.agent import AgentPipeline
from ascl.core.session import SessionStore
from ascl.core.types import Language
async def go():
    pipeline = AgentPipeline()
    sessions = SessionStore()
    s = await sessions.get_or_create(None)
    ans_en = await pipeline.answer(s, "What does the ASCL lab do?", Language.EN)
    ans_ar = await pipeline.answer(s, "ما هو مختبر ASCL؟", Language.AR)
    assert ans_en.language == Language.EN
    assert ans_ar.language == Language.AR
    print("EN:", ans_en.text[:120])
    print("AR:", ans_ar.text[:120])
asyncio.run(go())
PY
pass

echo
echo "========================================"
echo "All subsystems OK. Safe to run the full agent:"
echo "  python -m ascl.main"
echo "========================================"
