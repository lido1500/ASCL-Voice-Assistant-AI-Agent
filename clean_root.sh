#!/usr/bin/env bash
# clean_root.sh — Remove 0-byte garbage files left behind by a broken
# heredoc/shell paste in the ascl-voice-agent project root.
#
# Safety:
#   * Refuses to run unless invoked from inside the ascl-voice-agent dir.
#   * Backs up everything it removes to ./.trash_<timestamp>/ before deleting.
#   * Only touches files that match the known garbage names AND are 0 bytes.
#
# Usage:
#   cd ~/Downloads/ascl-voice-agent_V1/ascl-voice-agent
#   bash clean_root.sh

set -euo pipefail

# Guard: must be in the project root.
if [[ ! -f "pyproject.toml" || ! -d "src" ]]; then
    echo "ERROR: This does not look like the ascl-voice-agent root."
    echo "Expected pyproject.toml and src/ in the current directory."
    exit 1
fi

TRASH=".trash_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$TRASH"

# Exact filenames observed in the screenshot. Each is verified to be 0 bytes
# before deletion — anything non-empty is skipped and reported.
GARBAGE=(
    "continue" "done" "echo" "else:" "fi" "if" "new" "old"
    "path" "rm" "PYEOF" "rows=20"
    "--input-dir" "--out-dir" "--suffix"
    "name=voice_v2_20260426-055641_cold"
    "\"fig9_voice_breakdown.pdf\","
    "\"fig10_voice_cdf.pdf\","
    "f\"fig9_voice_breakdown{args.suffix}.pdf\""
    "f\"fig10_voice_cdf{args.suffix}.pdf\""
)

removed=0
skipped=0
missing=0

for name in "${GARBAGE[@]}"; do
    if [[ ! -e "$name" ]]; then
        missing=$((missing + 1))
        continue
    fi
    if [[ -s "$name" ]]; then
        echo "SKIP  (non-empty): $name"
        skipped=$((skipped + 1))
        continue
    fi
    mv -- "$name" "$TRASH/"
    echo "MOVED to trash:  $name"
    removed=$((removed + 1))
done

echo
echo "Summary:"
echo "  removed: $removed"
echo "  skipped (non-empty, left alone): $skipped"
echo "  missing (already gone):          $missing"
echo "  backup directory:                $TRASH"
echo
echo "Inspect $TRASH and delete it manually once you're satisfied:"
echo "  rm -rf $TRASH"
