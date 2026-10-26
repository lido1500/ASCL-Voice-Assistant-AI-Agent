#!/usr/bin/env bash
# =============================================================================
# ascl_save_final.sh — save the final ASCL voice agent safely on the Jetson
#
# Produces, in ~/ASCL_FINAL_BACKUP/<YYYYMMDD-HHMM>/ :
#   1. PRIVATE_full_*.tar.gz   everything needed to resume exactly where you are
#                              (code, .env files, Chroma index, AMANAH folders,
#                              dev snapshots). Mode 600. NEVER share or upload.
#   2. env_*.private           copy of the live .env (mode 600)
#   3. release_*.tar.gz        clean, shareable code: no secrets, no venv,
#                              no AMANAH, no patent text, no dev snapshots/junk
#   4. MANIFEST_release.txt    file list + SHA-256 of every file in the release
#   5. SYSTEM_SNAPSHOT.txt     JetPack, Python, pip freeze, Ollama models, power
#   6. SHA256SUMS.txt          checksums of the archives
#   7. RESTORE.md              how to bring it back
#
# The project folder itself is only READ, never modified.
#
# Usage:
#   bash ascl_save_final.sh                       # defaults
#   bash ascl_save_final.sh --with-venv           # also put .venv in the private archive
#   bash ascl_save_final.sh --copy-to /media/$USER/USB_NAME   # also copy + verify on USB
# =============================================================================
set -euo pipefail

PROJECT="${PROJECT:-$HOME/Downloads/ascl-voice-agent}"
STAMP="$(date +%Y%m%d-%H%M)"
DEST="${DEST:-$HOME/ASCL_FINAL_BACKUP/$STAMP}"
WITH_VENV=0
COPY_TO=""

while [ $# -gt 0 ]; do
  case "$1" in
    --with-venv) WITH_VENV=1; shift ;;
    --copy-to)   COPY_TO="${2:?--copy-to needs a path}"; shift 2 ;;
    -h|--help)   sed -n 2,25p "$0"; exit 0 ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done

ok()   { printf '  [OK]   %s\n' "$*"; }
warn() { printf '  [WARN] %s\n' "$*"; }
die()  { printf '  [FAIL] %s\n' "$*"; exit 1; }
step() { printf '\n== %s ==\n' "$*"; }

[ -f "$PROJECT/src/ascl/main.py" ] || die "project not found at $PROJECT (set PROJECT=...)"
PARENT="$(dirname "$PROJECT")"; NAME="$(basename "$PROJECT")"
umask 077
mkdir -p "$DEST"
echo "Project : $PROJECT"
echo "Output  : $DEST"

# -----------------------------------------------------------------------------
step "0. Lock down any earlier backup that may contain secrets"
for f in "$HOME"/ASCL_FINAL_BACKUP/*.tar.gz "$HOME"/ASCL_FINAL_BACKUP/env_*; do
  [ -e "$f" ] || continue
  chmod 600 "$f" && ok "chmod 600 $(basename "$f")"
done

# -----------------------------------------------------------------------------
step "1. PRIVATE full archive"
PRIV="$DEST/PRIVATE_full_${NAME}_${STAMP}.tar.gz"
EXCL=(--exclude='__pycache__' --exclude='.pytest_cache')
[ "$WITH_VENV" = 1 ] || EXCL+=(--exclude="$NAME/.venv")
tar -C "$PARENT" "${EXCL[@]}" -czf "$PRIV" "$NAME"
chmod 600 "$PRIV"
ok "$(du -h "$PRIV" | cut -f1)  $(basename "$PRIV")  (venv included: $WITH_VENV)"

if [ -f "$PROJECT/.env" ]; then
  cp "$PROJECT/.env" "$DEST/env_${STAMP}.private"; chmod 600 "$DEST/env_${STAMP}.private"
  ok "env_${STAMP}.private"
else
  warn "no .env in project"
fi

# -----------------------------------------------------------------------------
step "2. Clean release archive (allow-list)"
ALLOW=(src static data config scripts systemd eval tests docs paper demo
       requirements.txt requirements-jetson.txt requirements-freeze.txt
       pyproject.toml Makefile run_ascl.sh start_manual.sh activate_agent.sh
       README.md CHANGELOG.md LICENSE PROJECT_STRUCTURE.txt .gitignore
       ops .github CITATION.cff SECURITY.md CONTRIBUTING.md)
PRESENT=()
for item in "${ALLOW[@]}"; do [ -e "$PROJECT/$item" ] && PRESENT+=("$item"); done

REL="$DEST/release_${NAME}_${STAMP}.tar.gz"
TARU="${REL%.gz}"
tar -C "$PROJECT" \
  --exclude='__pycache__' --exclude='.pytest_cache' \
  --exclude='data/chroma' --exclude='data/audio_cache' \
  --exclude='src/amanah' --exclude='*amanah*' --exclude='*AMANAH*' \
  --exclude='.env' --exclude='.env.*' --exclude='*.private' \
  --exclude='*.bak' --exclude='*.pre_*' --exclude='*.phase_*' --exclude='*.cache_bak' \
  --exclude='*.pkg_a_baseline' --exclude='*.pre_strip' --exclude='*.broken' --exclude='*.v1' \
  --exclude='_pre_v*_backup' --exclude='.phase2_backup' --exclude='.v4_backup' \
  --exclude='data/knowledge.pre_v2_backup' \
  --transform "s,^,${NAME}/," \
  -cf "$TARU" "${PRESENT[@]}"
# .env.example is the only .env* file allowed; append it explicitly
[ -f "$PROJECT/.env.example" ] && tar -C "$PROJECT" --transform "s,^,${NAME}/," -rf "$TARU" .env.example
gzip -9 -f "$TARU"
ok "$(du -h "$REL" | cut -f1)  $(basename "$REL")"

# -----------------------------------------------------------------------------
step "3. Verify the release (extract to a temp folder and inspect)"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
tar -xzf "$REL" -C "$TMP"
R="$TMP/$NAME"

# 3a. secrets
LEAK=0
TOKEN="$(grep -E '^ASCL_ADMIN_TOKEN=' "$PROJECT/.env" 2>/dev/null | cut -d= -f2- | tr -d '"' || true)"
if [ -n "$TOKEN" ] && [ "${#TOKEN}" -ge 12 ] && grep -rqF -- "$TOKEN" "$R"; then
  warn "live ASCL_ADMIN_TOKEN value found in:"; grep -rlF -- "$TOKEN" "$R" | sed "s|$TMP/||;s|^|         |"; LEAK=1
fi
if grep -rIlE 'ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----' "$R" >/dev/null 2>&1; then
  warn "token/private-key pattern found in:"; grep -rIlE 'ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----' "$R" | sed "s|$TMP/||;s|^|         |"; LEAK=1
fi
if [ -n "$(find "$R" -name '.env*' ! -name '.env.example' -print -quit)" ]; then warn ".env file present in release"; LEAK=1; fi
if [ -n "$(find "$R" -ipath '*amanah*' -print -quit)" ]; then warn "AMANAH material present in release"; LEAK=1; fi
if [ "$LEAK" = 1 ]; then
  mv "$REL" "$REL.REJECTED"; chmod 600 "$REL.REJECTED"
  die "release rejected (renamed to .REJECTED). Fix the files above and re-run."
fi
ok "no secrets, no .env, no AMANAH material"

# 3b. completeness
check() { if eval "$2"; then ok "$1"; else warn "$1 — MISSING"; fi; }
check "verifier v3.1"               "grep -q 'Grounding verifier v3.1' '$R/src/ascl/llm/verifier.py'"
check "privacy classifier"          "[ -f '$R/src/ascl/rag/privacy_classifier.py' ]"
check "voice route (/v1/voice)"     "[ -f '$R/src/ascl/api/routes_voice.py' ]"
check "3-strike voice loop"         "grep -q 'stt_max_retries' '$R/src/ascl/controller/voice_loop.py'"
check "run_ascl.sh loads .env"      "grep -q 'source .env' '$R/run_ascl.sh'"
check "knowledge base 10 EN + 10 AR" "[ \$(ls '$R'/data/knowledge/en/*.md | wc -l) -eq 10 ] && [ \$(ls '$R'/data/knowledge/ar/*.md | wc -l) -eq 10 ]"
check "15 evaluation result folders" "[ \$(ls -d '$R'/eval/results/*/ | wc -l) -ge 15 ]"
check "kiosk ($(find "$R/static/kiosk" -type f | wc -l) files)" "[ -f '$R/static/kiosk/index.html' ]"
check "systemd unit"                "[ -f '$R/systemd/ascl-voice-agent.service' ]"

# 3c. every Python file compiles (in temp, nothing written to the project)
NPY=0; BAD=0
while IFS= read -r -d '' f; do
  NPY=$((NPY+1))
  python3 -c "import sys,ast; ast.parse(open(sys.argv[1],'rb').read(), sys.argv[1])" "$f" 2>/dev/null || { BAD=$((BAD+1)); warn "syntax: ${f#$TMP/}"; }
done < <(find "$R/src" "$R/scripts" "$R/eval/scripts" -name '*.py' -print0 2>/dev/null)
[ "$BAD" = 0 ] && ok "$NPY Python files parse" || warn "$BAD of $NPY Python files fail to parse"

# -----------------------------------------------------------------------------
step "4. Manifest, system snapshot, checksums"
( cd "$TMP" && find "$NAME" -type f -print0 | sort -z | xargs -0 sha256sum ) > "$DEST/MANIFEST_release.txt"
ok "MANIFEST_release.txt ($(wc -l < "$DEST/MANIFEST_release.txt") files)"

set +e +o pipefail   # snapshot is informational; never abort on a missing tool
{
  echo "# System snapshot — $(date -Is)"
  echo "## Host";        uname -a; cat /etc/nv_tegra_release 2>/dev/null | head -1
  dpkg-query --show nvidia-jetpack 2>/dev/null || true
  echo "## Power mode";  nvpmodel -q 2>/dev/null || echo "(run: sudo nvpmodel -q)"
  echo "## Python";      "$PROJECT/.venv/bin/python" -V 2>&1 || true
  echo "## pip freeze";  "$PROJECT/.venv/bin/pip" freeze 2>/dev/null || true
  echo "## Ollama";      ollama --version 2>/dev/null || true; ollama list 2>/dev/null || true
  echo "## Piper";       ls -l /opt/piper/voices 2>/dev/null || true
  echo "## SQLite";      ls /opt/sqlite/lib 2>/dev/null | head -5 || true
  echo "## .env keys (values hidden)"; { grep -oE '^[A-Z_]+=' "$PROJECT/.env" 2>/dev/null || true; } | tr -d '=' | tr '\n' ' '; echo
  echo "## Project root zero-byte leftovers (safe to delete later)"
  find "$PROJECT" -maxdepth 1 -type f -size 0 -printf '%f\n' 2>/dev/null
} > "$DEST/SYSTEM_SNAPSHOT.txt" 2>&1
set -e -o pipefail
ok "SYSTEM_SNAPSHOT.txt"

( cd "$DEST" && sha256sum ./*.tar.gz > SHA256SUMS.txt )
ok "SHA256SUMS.txt"

cat > "$DEST/RESTORE.md" <<EOF
# Restore — ASCL voice agent (saved $STAMP)

## A. Same Jetson, exact state (private archive)
    mkdir -p ~/Downloads && cd ~/Downloads
    mv ascl-voice-agent ascl-voice-agent.old 2>/dev/null || true
    tar -xzf "$PRIV"
    cd ascl-voice-agent
    # without --with-venv the venv must be rebuilt:
    [ -d .venv ] || { python3.8 -m venv .venv && .venv/bin/pip install --upgrade pip wheel setuptools \\
       && .venv/bin/pip install https://developer.download.nvidia.com/compute/redist/jp/v512/pytorch/torch-2.0.0+nv23.05-cp38-cp38-linux_aarch64.whl \\
       && .venv/bin/pip install -r requirements.txt; }
    ./run_ascl.sh

## B. New Jetson or sharing (clean release)
    tar -xzf release_${NAME}_${STAMP}.tar.gz && cd ${NAME}
    bash scripts/install_jetson.sh
    cp /path/to/env_${STAMP}.private .env      # or start from .env.example
    ollama pull qwen2.5:7b-instruct-q4_K_M && ollama pull qwen2.5:3b
    source activate_agent.sh && python -m ascl.rag.ingest --clear   # expect 91 chunks
    ./run_ascl.sh

## Verify archive integrity at any time
    cd "$DEST" && sha256sum -c SHA256SUMS.txt
EOF
ok "RESTORE.md"

# -----------------------------------------------------------------------------
if [ -n "$COPY_TO" ]; then
  step "5. Copy to $COPY_TO and verify"
  [ -d "$COPY_TO" ] && [ -w "$COPY_TO" ] || die "$COPY_TO is not a writable folder"
  TARGET="$COPY_TO/ASCL_FINAL_BACKUP_$STAMP"
  mkdir -p "$TARGET"; cp -a "$DEST"/. "$TARGET"/; sync
  ( cd "$TARGET" && sha256sum -c --quiet SHA256SUMS.txt ) && ok "copy verified at $TARGET" || die "checksum mismatch on copy"
fi

step "Done"
ls -lh "$DEST"
cat <<EOF

KEEP PRIVATE : PRIVATE_full_*.tar.gz and env_*.private  (secrets + AMANAH code)
SAFE TO SHARE: release_*.tar.gz, MANIFEST_release.txt, RESTORE.md
Next        : keep a second copy off the Jetson (USB / university drive):
              bash $0 --copy-to /media/\$USER/<USB_NAME>
EOF
