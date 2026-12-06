# AI-usage log

Person C (Manahil). Add your own rows below; A and B each add theirs.

| Date | Tool | What was asked | What we did with it | Why / how it was checked |
|---|---|---|---|---|
| 2026-12-04 | Claude | Scaffold for Person C: compose, k8s manifests, gateway (Express/TS), UI (React), GitHub Actions, Jenkinsfile, scripts, docs | Unpacked it, ran it locally with Docker Compose, then on kind | Ran the app, the 9 gateway tests, the UI tests and the smoke test ourselves |
| 2026-12-04 | Claude | Fix local problems: port 5432 already in use, Postgres healthcheck spam, comma not typeable in skills field | Applied the changes (compose port 5433, `pg_isready -d`, raw text state in the profile form) | Re-ran the stack and checked the UI behaved |
| 2026-12-04 | Claude | Move run state out of gateway memory after the smoke test returned 404 across two pods | Replaced it with a Redis-backed run store | Smoke test passed with two gateway pods |
| 2026-12-04 | Claude | AgenticOps service (traces, budgets, replay, registry, eval harness, drift, dashboard) | Deployed it; generated traffic and read the dashboard | 18 unit tests; dashboard filled from real mock traffic |
| 2026-12-05 | Claude | Diagnose failing CI (ruff import order, duplicate `src` package for mypy, two CRITICAL CVEs in images) | Applied `ruff --fix`, per-service mypy, `apk upgrade` and npm removal in runtime images | CI went from red to green on the PR |
| 2026-12-05 | Claude | Set up Jenkins in a container (plugins, docker CLI + buildx, kubeconfig credential) and fix its pipeline | Ran builds #1 to #6 until green | Red builds kept in Jenkins history as evidence |
| 2026-12-05 | Claude | Requests/limits from a load test; Jenkins applies rendered manifests | Ran the load test, applied the new values through a PR | `kubectl top`, HPA scaled to 5, 0 restarts after load |
| 2026-12-06 | Claude | Review `main` against the Person C checklist; draft report | Added the contribution table, limits section, this log | Compared against the repo contents |
