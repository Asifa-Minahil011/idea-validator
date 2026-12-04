#!/usr/bin/env bash
# Waits for the evaluation Job, then compares its result with the stored baseline.
# Fails (non-zero) if agreement drops more than TOLERANCE below baseline.
set -euo pipefail
NS=idea-validator
TOLERANCE="${TOLERANCE:-0.02}"
kubectl -n $NS wait --for=condition=complete job/evaluation --timeout=900s || {
  kubectl -n $NS logs job/evaluation --tail=50; echo "evaluation job failed"; exit 1; }
kubectl -n $NS logs job/evaluation | tail -1 > eval/latest.json
python3 - <<'PY'
import json, sys, os
tol = float(os.environ.get("TOLERANCE", "0.02"))
latest = json.load(open("eval/latest.json"))
base = json.load(open("eval/baseline.json"))
drop = base["agreement"] - latest["agreement"]
print(f"agreement now={latest['agreement']:.3f} baseline={base['agreement']:.3f} drop={drop:.3f}")
if latest.get("false_go", 0) > base.get("false_go", 0):
    print("false GOs increased"); sys.exit(1)
sys.exit(1 if drop > tol else 0)
PY
