#!/usr/bin/env bash
# Live test script — pass any URL or interactively try the API.
# Usage:
#   ./scripts/live_test.sh https://github.com
#   ./scripts/live_test.sh                    # interactive prompts

set -e
API="${API:-http://localhost:8000}"
KEY="${API_KEY:-pdsk_demo}"

if [ -n "$1" ]; then
  URL="$1"
else
  echo "Enter a URL to test (or paste one):"
  read -r URL
fi

if [ -z "$URL" ]; then
  echo "No URL given. Example: $0 https://github.com"
  exit 1
fi

echo ""
echo "→ POST $API/v1/check/url"
echo "  url: $URL"
echo ""
RESP=$(curl -sS -X POST "$API/v1/check/url" \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $KEY" \
  -d "{\"url\": \"$URL\"}")
echo "$RESP" | python3 -m json.tool 2>/dev/null || echo "$RESP"
echo ""
VERDICT=$(echo "$RESP" | python3 -c "import json,sys; print(json.load(sys.stdin)['verdict'])" 2>/dev/null || echo "?")
CONF=$(echo "$RESP" | python3 -c "import json,sys; print(json.load(sys.stdin)['confidence'])" 2>/dev/null || echo "?")
echo "════════════════════════════════════════"
printf "  Verdict: %-12s  Confidence: %s\n" "$VERDICT" "$CONF"
echo "════════════════════════════════════════"
