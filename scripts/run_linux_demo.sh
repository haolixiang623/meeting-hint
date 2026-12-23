#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 -m venv .venv
source .venv/bin/activate
pip -q install -e '.[dev]'

TOKEN="${MEETING_HINT_WEBHOOK_TOKEN:-test-token}"
PORT="${PORT:-8765}"

python -m meeting_hint.mock_webhook --port "$PORT" --token "$TOKEN" --save /tmp/meeting-hint-hook.json &
WH_PID=$!
cleanup() { kill $WH_PID 2>/dev/null || true; wait $WH_PID 2>/dev/null || true; }
trap cleanup EXIT
sleep 0.4

export MEETING_HINT_WEBHOOK_URL="http://127.0.0.1:${PORT}/hook"
export MEETING_HINT_WEBHOOK_TOKEN="$TOKEN"

python -m meeting_hint.cli demo --interval 2 --duration 7 --realtime --pause-at 2 --pause-for 1.5

echo "Webhook dump:"
curl -s "http://127.0.0.1:${PORT}/dump" | python -m json.tool
