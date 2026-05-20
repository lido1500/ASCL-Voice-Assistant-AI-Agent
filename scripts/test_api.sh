#!/bin/bash
# Bilingual API smoke test with latency measurements.
set -e
REPO_ROOT="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
cd "$REPO_ROOT"
source activate_agent.sh 2>/dev/null || true

PORT="${ASCL_PORT:-8080}"
HEALTH="http://127.0.0.1:${PORT}/healthz"
CHAT="http://127.0.0.1:${PORT}/v1/chat"

echo "[test] starting agent in API-only mode..."
"$REPO_ROOT/run_ascl.sh" api > /tmp/ascl_test.log 2>&1 &
API_PID=$!
trap "kill $API_PID 2>/dev/null; wait 2>/dev/null; echo '[test] done'" EXIT

printf "[test] waiting for /healthz "
for i in $(seq 1 60); do
  sleep 2
  if curl -sf "$HEALTH" > /dev/null 2>&1; then
    printf " ready after %ds\n" $((i*2))
    break
  fi
  printf "."
done

ask() {
  local label="$1"
  local question="$2"
  local start_ms end_ms elapsed_ms
  echo ""
  echo "=========== $label ==========="
  echo "Q: $question"
  start_ms=$(date +%s%3N)
  local resp
  resp=$(curl -s -X POST "$CHAT" -H "Content-Type: application/json" \
    --data-raw "$(python3 -c "import json,sys; print(json.dumps({'message': sys.argv[1]}))" "$question")")
  end_ms=$(date +%s%3N)
  elapsed_ms=$((end_ms - start_ms))
  echo "$resp" | python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print('A   :', d.get('reply',''))
    print('LANG:', d.get('language',''), '| GROUNDED:', d.get('grounded',''))
except Exception as e:
    print('ERROR:', e)
    print(sys.stdin.read())
"
  echo "TIME: ${elapsed_ms} ms"
}

echo ""
echo "=========== HEALTHZ ==========="
curl -s "$HEALTH" | python3 -m json.tool

ask "EN: lab focus"       "What does the ASCL lab focus on?"
ask "EN: lab leader"      "Who is the lab leader?"
ask "EN: projects"        "Tell me about the research projects."
ask "EN: partnerships"    "Which universities does the lab partner with?"
ask "AR: مشاريع"          "ما هي مشاريع مختبر ASCL؟"
ask "AR: قائد"            "من هو قائد المختبر؟"
ask "AR: باحثون"          "من هم الباحثون في المختبر؟"
ask "AR: حقوق النشر"      "ما هي حقوق النشر المسجلة في المختبر؟"
ask "OOS: France"         "What is the capital of France?"
ask "OOS: weather"        "What is the weather today in Riyadh?"
ask "OOS (AR)"            "ما هي عاصمة مصر؟"

echo ""
echo "[test] complete. Log at /tmp/ascl_test.log"
