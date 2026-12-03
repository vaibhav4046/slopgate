#!/bin/bash
# Verify the REAL frontend lib code against the REAL broker, without a
# browser (this cell's Chromium blocks localhost HTTP).
#
#   1. Transpile web/src/lib/{api,mock,diagnose,types}.ts to /tmp with tsc.
#   2. Start the broker on :8123, run the driver in live mode.
#   3. Stop the broker, run the driver against a dead port (C5 checks).
#
# Usage: ./scripts/verify-live-frontend.sh
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP=/tmp/slopgate-live-frontend
rm -rf "$TMP"; mkdir -p "$TMP"
cd "$ROOT/web"
npx tsc src/lib/api.ts src/lib/mock.ts src/lib/diagnose.ts src/lib/types.ts \
  --outDir "$TMP" --module commonjs --target es2020 --moduleResolution node \
  --esModuleInterop --skipLibCheck --allowImportingTsExtensions false 2>&1 | grep -v "^$" || true
cp "$ROOT/scripts/verify-live-frontend.mjs" "$TMP/"
cd "$ROOT/backend"
.venv/bin/python -m uvicorn app:app --port 8123 >/tmp/slopgate-live-frontend-broker.log 2>&1 &
BROKER=$!
trap 'kill $BROKER 2>/dev/null || true' EXIT
for i in $(seq 1 60); do
  if curl -sf http://127.0.0.1:8123/health/ready >/dev/null 2>&1; then break; fi
  sleep 0.5
done
echo "== live mode (broker up) =="
NEXT_PUBLIC_SLOPGATE_API_URL=http://127.0.0.1:8123 node "$TMP/verify-live-frontend.mjs" live
kill $BROKER; trap - EXIT; sleep 1
echo ""
echo "== down mode (backend unreachable, C5) =="
NEXT_PUBLIC_SLOPGATE_API_URL=http://127.0.0.1:8999 node "$TMP/verify-live-frontend.mjs" down
echo ""
echo "LIVE-FRONTEND CHECK: PASS"
