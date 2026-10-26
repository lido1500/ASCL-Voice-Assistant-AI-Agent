#!/usr/bin/env bash
# =============================================================================
# find_ascl_on_jetson.sh — locate and audit the ASCL voice agent on the Jetson
#
# Read-only: it changes nothing. Run as the normal user (walidel-shafai):
#     bash find_ascl_on_jetson.sh | tee ~/ascl_audit.txt
# =============================================================================
set -u

hr() { printf '\n==== %s ====\n' "$1"; }

hr "1. Candidate project folders"
CANDIDATES=()
for d in "$HOME/Downloads/ascl-voice-agent" \
         "$HOME/Downloads/ascl-voice-agent-publish" \
         "$HOME/ascl-voice-agent" \
         "$HOME/ASCL-Voice-Assistant-AI-Agent"; do
  [ -f "$d/src/ascl/main.py" ] && CANDIDATES+=("$d")
done
# Wider search (any folder holding src/ascl/main.py), bounded depth
while IFS= read -r f; do
  d="$(dirname "$(dirname "$(dirname "$f")")")"
  case " ${CANDIDATES[*]-} " in *" $d "*) ;; *) CANDIDATES+=("$d");; esac
done < <(find "$HOME" /opt -maxdepth 6 -path '*/src/ascl/main.py' 2>/dev/null)

if [ "${#CANDIDATES[@]}" -eq 0 ]; then
  echo "No ASCL project found under \$HOME or /opt."; exit 1
fi
for d in "${CANDIDATES[@]}"; do
  printf '%s   (last modified: %s, size: %s)\n' "$d" \
    "$(find "$d/src" -name '*.py' -printf '%TY-%Tm-%Td %TH:%TM\n' 2>/dev/null | sort | tail -1)" \
    "$(du -sh "$d" 2>/dev/null | cut -f1)"
done

hr "2. Which folder does the boot service run?"
UNIT=/etc/systemd/system/ascl-voice-agent.service
if [ -f "$UNIT" ]; then
  grep -E '^(WorkingDirectory|ExecStart|EnvironmentFile)=' "$UNIT"
  echo "enabled: $(systemctl is-enabled ascl-voice-agent 2>/dev/null)   active: $(systemctl is-active ascl-voice-agent 2>/dev/null)"
else
  echo "No systemd unit installed."
fi

for d in "${CANDIDATES[@]}"; do
  hr "3. Audit: $d"
  cd "$d" || continue

  echo "-- git:"
  if [ -d .git ]; then git log -1 --format='   %h %ci %s' 2>/dev/null; git status --short | head -5
  else echo "   not a git checkout"; fi

  echo "-- paper core:"
  grep -q 'Grounding verifier v3.1' src/ascl/llm/verifier.py 2>/dev/null \
    && echo "   [OK] verifier v3.1" || echo "   [--] verifier v3.1 NOT found"
  grep -q 'source .env' run_ascl.sh 2>/dev/null \
    && echo "   [OK] run_ascl.sh loads .env" || echo "   [--] run_ascl.sh does NOT load .env"
  [ -f src/ascl/rag/privacy_classifier.py ] && echo "   [OK] privacy classifier"
  echo "   knowledge files: EN=$(ls data/knowledge/en/*.md 2>/dev/null | wc -l)  AR=$(ls data/knowledge/ar/*.md 2>/dev/null | wc -l)  (expect 10/10)"
  echo "   eval result folders: $(ls -d eval/results/*/ 2>/dev/null | wc -l)  (expect 15)"

  echo "-- post-paper demo layer (GUI chat, 30 Apr):"
  [ -f src/ascl/api/routes_voice.py ] && echo "   [OK] routes_voice.py (/v1/voice)" || echo "   [--] no routes_voice.py"
  grep -q 'voice/healthz' src/ascl/api/routes_voice.py 2>/dev/null && echo "   [OK] /v1/voice/healthz"
  grep -rq '_contains_arabic' src/ascl 2>/dev/null && echo "   [OK] Arabic-script reply enforcement"
  grep -rq 'greeting' src/ascl/api 2>/dev/null && echo "   [OK] greeting endpoint"
  echo "   kiosk files: $(find static/kiosk -type f 2>/dev/null | wc -l)  (2 = minimal, ~30+ = GUI v3.x)"

  echo "-- .env (deployed cell = qwen2.5:7b-instruct-q4_K_M, tau 0.85):"
  if [ -f .env ]; then
    grep -E '^(LLM_MODEL|VERIFIER_MODEL|VERIFIER_REJECTION_THRESHOLD|USE_VERIFIER|USE_PRIVACY|WHISPER_DEVICE|WHISPER_COMPUTE_TYPE|MIC_DEVICE|SPEAKER_DEVICE|ENABLE_VOICE_LOOP)=' .env | sed 's/^/   /'
    grep -q '^ASCL_ADMIN_TOKEN=' .env && echo "   ASCL_ADMIN_TOKEN=<set, hidden>"
  else
    echo "   [--] no .env"
  fi

  echo "-- runtime assets:"
  [ -d .venv ] && echo "   [OK] .venv ($(.venv/bin/python -V 2>&1))" || echo "   [--] no .venv"
  [ -d data/chroma ] && echo "   [OK] data/chroma index present" || echo "   [--] no Chroma index (run ingest)"
  cd - >/dev/null || true
done

hr "4. Patch bundles still in ~/Downloads"
ls -la "$HOME"/Downloads/*.zip 2>/dev/null | grep -iE 'ascl|gui|voice|release|final' || echo "none"

hr "5. System prerequisites"
[ -f /opt/sqlite/lib/libsqlite3.so ] && echo "[OK] /opt/sqlite" || echo "[--] /opt/sqlite missing"
[ -x /opt/piper/piper ] && echo "[OK] Piper binary" || echo "[--] Piper missing"
ls /opt/piper/voices/*.onnx 2>/dev/null | sed 's/^/     /'
if command -v ollama >/dev/null; then echo "[OK] Ollama:"; ollama list 2>/dev/null | sed 's/^/     /'; else echo "[--] Ollama missing"; fi
echo "power mode: $(sudo -n nvpmodel -q 2>/dev/null | head -1 || echo 'run: sudo nvpmodel -q')"
