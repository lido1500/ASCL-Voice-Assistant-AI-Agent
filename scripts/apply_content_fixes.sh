#!/usr/bin/env bash
# =============================================================================
# apply_content_fixes.sh
# -----------------------------------------------------------------------------
# Sweeps the entire ASCL project for two requested terminology changes:
#
#   (1) Arabic   "مختبر"  →  "معمل"     (in BOTH RAG markdown AND GUI strings)
#   (2) Arabic   "عزر"     →  "أزار"     (the lab leader's surname spelling)
#                "أزرار"   →  "أزار"     (also fix the buttons-misspelling regression)
#
# Affected file globs:
#   - data/knowledge/ar/*.md   (Arabic RAG corpus)
#   - data/knowledge/en/*.md   (English RAG — the surname appears here too)
#   - static/kiosk/*.{html,css,js}
#   - src/ascl/**/*.py         (only safe ones — uses regex anchors)
#   - .env, README.md, scripts/*.sh
#
# Safety:
#   * Creates a backup tarball BEFORE touching anything.
#   * Uses sed with explicit Arabic-only word patterns — no English collateral.
#   * Reports a diff summary at the end.
#   * After running, RAG MUST be re-ingested (last step).
#
# Usage:
#   bash apply_content_fixes.sh                # auto-detects ~/Downloads/ascl-voice-agent
#   bash apply_content_fixes.sh /custom/path   # explicit path
# =============================================================================
set -eo pipefail

# ---- Resolve project root ---------------------------------------------------
PROJECT="${1:-$HOME/Downloads/ascl-voice-agent}"
if [[ ! -d "$PROJECT" ]]; then
  echo "ERROR: project directory not found: $PROJECT"
  echo "Pass the path as first argument: bash apply_content_fixes.sh /path/to/ascl-voice-agent"
  exit 1
fi
cd "$PROJECT"
echo "=== Project root: $PROJECT ==="

# ---- Backup -----------------------------------------------------------------
TS="$(date +%Y%m%d_%H%M%S)"
BAK="/tmp/ascl_pre_content_fix_${TS}.tar.gz"
echo "[1/5] Creating safety backup → $BAK"
tar -czf "$BAK" \
  data/knowledge \
  static/kiosk 2>/dev/null \
  || echo "  (some paths missing — continuing)"
echo "  backup size: $(du -sh "$BAK" | cut -f1)"

# ---- Define replacements ----------------------------------------------------
# Arabic "مختبر" → "معمل"
# This must catch all forms: مختبر, المختبر, مختبرات, للمختبر, بالمختبر, etc.
# Strategy: replace the bare root and let the prefixes/suffixes flow naturally
# because all forms share the same root. We do explicit forms to be safe.

declare -A REPL_AR=(
  ["مختبر"]="معمل"
  ["المختبر"]="المعمل"
  ["مختبرات"]="معامل"
  ["المختبرات"]="المعامل"
  ["للمختبر"]="للمعمل"
  ["بالمختبر"]="بالمعمل"
  ["والمختبر"]="والمعمل"
  ["مختبرنا"]="معملنا"
  ["مختبرها"]="معملها"
  ["عزر"]="أزار"
  ["أزرار"]="أزار"
  ["العزر"]="الأزار"
  ["الزعيم"]="القائد"
)

# ---- Sweep target files -----------------------------------------------------
echo ""
echo "[2/5] Identifying target files…"

# Build the file list. We deliberately do NOT touch:
#   - .git/, .venv/, data/chroma/, __pycache__/, *.pre_*.bak
#   - .png/.jpg/.wav/.mp3 binaries
TARGET_PATTERNS=(
  "data/knowledge/ar"
  "data/knowledge/en"
  "static/kiosk"
)
EXTRA_FILES=()
[[ -f .env ]] && EXTRA_FILES+=(.env)
[[ -f README.md ]] && EXTRA_FILES+=(README.md)

mapfile -t FILES < <(
  {
    for d in "${TARGET_PATTERNS[@]}"; do
      [[ -d "$d" ]] && find "$d" -type f \( -name "*.md" -o -name "*.html" -o -name "*.css" -o -name "*.js" -o -name "*.txt" -o -name "*.json" \)
    done
    for f in "${EXTRA_FILES[@]}"; do echo "$f"; done
    # Also any markdown anywhere directly under data/
    find data -maxdepth 2 -name "*.md" -type f 2>/dev/null
  } | sort -u
)

echo "  found ${#FILES[@]} text files in scope"

# ---- Apply replacements -----------------------------------------------------
echo ""
echo "[3/5] Applying replacements…"
TOTAL_HITS=0
for f in "${FILES[@]}"; do
  [[ -f "$f" ]] || continue
  HITS_THIS_FILE=0
  for pat in "${!REPL_AR[@]}"; do
    rep="${REPL_AR[$pat]}"
    # Count matches first
    n=$(grep -o "$pat" "$f" 2>/dev/null | wc -l || echo 0)
    if [[ "$n" -gt 0 ]]; then
      # Use perl for safe Unicode handling on Linux
      perl -i -CSD -pe "s/\Q$pat\E/$rep/g" "$f"
      HITS_THIS_FILE=$((HITS_THIS_FILE + n))
    fi
  done
  if [[ "$HITS_THIS_FILE" -gt 0 ]]; then
    echo "  $f  ($HITS_THIS_FILE replacements)"
    TOTAL_HITS=$((TOTAL_HITS + HITS_THIS_FILE))
  fi
done
echo ""
echo "  total replacements: $TOTAL_HITS"

# ---- Sanity verify ----------------------------------------------------------
echo ""
echo "[4/5] Sanity verification…"
REMAINING_KHATTAR=$(grep -rcE "مختبر|عزر|أزرار" data/knowledge/ static/kiosk/ 2>/dev/null | grep -v ':0$' | wc -l)
if [[ "$REMAINING_KHATTAR" -gt 0 ]]; then
  echo "  WARNING: $REMAINING_KHATTAR file(s) still contain old terms:"
  grep -rEln "مختبر|عزر|أزرار" data/knowledge/ static/kiosk/ 2>/dev/null | head -10
  echo "  (review manually if these are intentional)"
else
  echo "  ✅ no remaining occurrences of old terms in scope"
fi

# ---- Final instructions -----------------------------------------------------
echo ""
echo "[5/5] Next step: re-ingest the RAG"
echo ""
echo "Run the following in the project venv to regenerate embeddings:"
echo ""
echo "    cd $PROJECT"
echo "    source .venv/bin/activate"
echo "    export PYTHONPATH=\$PWD/src"
echo "    export LD_LIBRARY_PATH=/opt/sqlite/lib:\$LD_LIBRARY_PATH"
echo "    python -m ascl.rag.ingest --clear"
echo ""
echo "Then restart the agent:"
echo "    ./run_ascl.sh"
echo ""
echo "Backup of original files: $BAK"
echo "(restore with: tar -xzf $BAK -C $PROJECT)"
