# Screenshots you own (Person C) and how to produce each

| # | Screenshot | How |
|---|---|---|
| 1 | Protected `main` + PR with required checks | GitHub: Settings > Branches > rule (require PR, 1 review, required checks: gateway, ui, python, retrieval-gate, docker, manifests). Open any PR. |
| 2 | Merge-conflict PR (with B) | Two branches edit the same line of `README.md`; merge one, then resolve the conflict in the second PR. |
| 3 | Green and failing GitHub Actions run | Push a branch with a deliberate failing test (e.g. change an expected value in `gateway.test.ts`), screenshot, then fix. |
| 4 | Green and failing Jenkins run | Same: break `scripts/smoke_test.sh` expectation or a test, screenshot, revert. |
| 5 | All pods running | `kubectl -n idea-validator get pods` |
| 6 | Rollout and rollback | `kubectl set image deploy/gateway gateway=localhost:5001/gateway:BAD` (bad tag), `rollout status` shows stuck, then `kubectl rollout undo deploy/gateway`. maxUnavailable 0 keeps the old pods serving. |
| 7 | NetworkPolicy test (A owns, you provide cluster) | `./scripts/netpol-test.sh` |
| 8 | UI: profile, Discover results, verdict card | http://idea.local |
| 9 | Challenge, what-if v2, INSUFFICIENT EVIDENCE (with B) | Click Challenge on a row; Apply under "What would make this GO"; INSUFFICIENT needs B's engine (or edit the mock). |
| 10 | Trace, dashboard, drift report | Once `/trace`, dashboard and drift report exist. |
| 11 | Autoscaler | `kubectl get hpa -n idea-validator` during a load test. |
