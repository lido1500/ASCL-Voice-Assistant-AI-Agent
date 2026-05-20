#!/bin/bash
# Merge privacy_queries.jsonl into the main eval_queries.jsonl.
# Idempotent: appends only if the privacy IDs are not already present.

REPO_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
cd "$REPO_ROOT" || exit 1

MAIN="$REPO_ROOT/eval/data/eval_queries.jsonl"
PRIV="$REPO_ROOT/eval/data/privacy_queries.jsonl"

if [ ! -f "$MAIN" ]; then
  echo "ERROR: main eval_queries.jsonl not found at $MAIN"
  exit 1
fi
if [ ! -f "$PRIV" ]; then
  echo "ERROR: privacy_queries.jsonl not found at $PRIV"
  echo "       (Should be at: $PRIV)"
  exit 1
fi

# Backup main file before mutating.
cp "$MAIN" "$MAIN.pre_privacy_merge"

# Use Python to merge by id field.
python3 - <<PYEOF
import json
from pathlib import Path

main_path = Path("$MAIN")
priv_path = Path("$PRIV")

main_rows = [json.loads(l) for l in main_path.read_text().splitlines() if l.strip()]
priv_rows = [json.loads(l) for l in priv_path.read_text().splitlines() if l.strip()]
existing_ids = {r['id'] for r in main_rows}

added = 0
for r in priv_rows:
    if r['id'] not in existing_ids:
        main_rows.append(r)
        added += 1

with main_path.open('w', encoding='utf-8') as f:
    for r in main_rows:
        f.write(json.dumps(r, ensure_ascii=False) + '\n')

print(f"Merged {added} privacy queries into eval_queries.jsonl (total now {len(main_rows)})")
PYEOF

echo ""
echo "Final eval_queries.jsonl breakdown:"
python3 -c "
import json
from collections import Counter
with open('$MAIN') as f:
    rows = [json.loads(l) for l in f if l.strip()]
c = Counter((r['lang'], r['category']) for r in rows)
for k, v in sorted(c.items()):
    print(f'  {k[0]:>3} {k[1]:<22} {v}')
print(f'  TOTAL: {len(rows)}')
"
