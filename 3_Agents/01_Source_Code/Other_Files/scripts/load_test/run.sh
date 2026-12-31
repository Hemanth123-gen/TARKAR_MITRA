#!/usr/bin/env bash
# Load test:  bash scripts/load_test/run.sh <base-url> [users=100] [seconds=120]
# Example:    bash scripts/load_test/run.sh https://takrarmitra.duckdns.org/staging 100 120
# Optional env: OFFICER_TOKEN (officer queue), STORE_TOKEN (supervisor token -> result shown in Trust Centre),
#               INSECURE=1 for the laptop's self-signed certificate.
set -euo pipefail
BASE="${1:?base url}"; USERS="${2:-100}"; SECS="${3:-120}"
DIR="$(cd "$(dirname "$0")" && pwd)"; OUT="$DIR/results"; mkdir -p "$OUT"
[ -x "$DIR/.venv/Scripts/python" ] || [ -x "$DIR/.venv/bin/python" ] || { uv venv -q --python 3.12 "$DIR/.venv"; uv pip install -q --python "$DIR/.venv" -r "$DIR/requirements.txt"; }
PY="$DIR/.venv/Scripts/python"; [ -x "$PY" ] || PY="$DIR/.venv/bin/python"
"$PY" -m locust -f "$DIR/locustfile.py" --host "$BASE" --headless -u "$USERS" -r "$(( USERS / 10 + 1 ))" \
  -t "${SECS}s" --csv "$OUT/run" --only-summary || true
JSON=$("$PY" "$DIR/summarize.py" "$OUT/run" "$BASE" "$USERS" "$SECS")
echo "$JSON" | "$PY" -m json.tool | head -12
if [ -n "${STORE_TOKEN:-}" ]; then
  curl -s ${INSECURE:+-k} -X POST "$BASE/api/v1/trust/load-test" -H "Authorization: Bearer $STORE_TOKEN" \
       -H "Content-Type: application/json" -d "$JSON" -o /dev/null -w "stored in Trust Centre: HTTP %{http_code}\n"
fi
