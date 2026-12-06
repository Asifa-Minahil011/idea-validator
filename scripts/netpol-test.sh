#!/usr/bin/env bash
# NetworkPolicy demonstration (screenshot this).
# A non-M5 pod must FAIL to reach the internet; a pod labelled egress=internet must SUCCEED.
set -uo pipefail
NS=idea-validator
URL="${URL:-https://api.github.com}"

echo "== non-M5 pod (no egress label): expect FAIL"
kubectl -n $NS run netpol-blocked --rm -i --restart=Never --image=curlimages/curl:8.10.1 --labels="app=netpol-blocked" -- \
  curl -sS -m 8 -o /dev/null -w "HTTP %{http_code}\n" "$URL"
BLOCKED=$?

echo "== M5-style pod (label egress=internet): expect SUCCESS"
kubectl -n $NS run netpol-allowed --rm -i --restart=Never --image=curlimages/curl:8.10.1 --labels="app=tools,egress=internet" -- \
  curl -sS -m 8 -o /dev/null -w "HTTP %{http_code}\n" "$URL"
ALLOWED=$?

echo
if [ $BLOCKED -ne 0 ] && [ $ALLOWED -eq 0 ]; then echo "NETPOL TEST PASSED"; else echo "NETPOL TEST FAILED (blocked=$BLOCKED allowed=$ALLOWED)"; exit 1; fi
