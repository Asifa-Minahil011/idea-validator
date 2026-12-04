#!/usr/bin/env bash
# Smoke test against the deployed system. BASE defaults to the ingress host.
set -euo pipefail
BASE="${BASE:-http://idea.local}"
fail() { echo "SMOKE FAIL: $1"; exit 1; }

curl -fsS "$BASE/api/health" >/dev/null || fail "gateway /health"
curl -fsS "$BASE/api/ready"  >/dev/null || fail "gateway /ready (db or redis down)"
curl -fsS "$BASE/health"     >/dev/null || fail "ui /health"
curl -fsS "$BASE/config.json" | grep -q apiBaseUrl || fail "ui /config.json has no apiBaseUrl"

EMAIL="smoke-$(date +%s)@example.com"
TOKEN=$(curl -fsS -X POST "$BASE/api/auth/register" -H 'content-type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"smoke-test-pass\"}" | sed -E 's/.*"token":"([^"]+)".*/\1/')
[ -n "$TOKEN" ] || fail "register"
curl -fsS "$BASE/api/profile" -H "authorization: Bearer $TOKEN" | grep -q hours_per_week || fail "profile"
RUN=$(curl -fsS -X POST "$BASE/api/validate" -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"idea":"A tool that turns lecture recordings into flashcards"}' | sed -E 's/.*"run_id":"([^"]+)".*/\1/')
[ -n "$RUN" ] || fail "validate"
for _ in $(seq 1 30); do
  STATUS=$(curl -fsS "$BASE/api/runs/$RUN" -H "authorization: Bearer $TOKEN" | sed -E 's/.*"status":"([^"]+)".*/\1/')
  [ "$STATUS" = "done" ] && { echo "SMOKE OK"; exit 0; }
  sleep 1
done
fail "run did not finish"
