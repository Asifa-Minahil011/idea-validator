# Idea Generator with Go / No-Go

CS4032 semester project: a multi-agent system that proposes project ideas (Discover) and returns a
GO / PIVOT / NO-GO / INSUFFICIENT EVIDENCE verdict with evidence (Validate). Everything runs on Kubernetes.
Architecture, modules and contracts: `docs/contracts.md`. Decision records: `docs/decisions/`.

## Quick start (development, Docker Compose)

```bash
cp .env.example .env            # edit secrets
docker compose up --build       # postgres, redis, gateway (:8000), ui (:3000)
```

Open http://localhost:3000, register, save a profile, then Discover or Validate.
With `ORCHESTRATOR_URL` empty, the gateway uses a **mock orchestrator and verdict** so the whole UI works
before Person A and B's services exist. Put `[deep]` anywhere in an idea to see the approval prompt.

Run the checks locally:

```bash
cd services/gateway && npm ci && npm run lint && npm test
cd services/ui      && npm ci && npm run lint && npm test && npm run build
```

## Run on Kubernetes (kind + Calico)

Prerequisites: Docker, kind, kubectl.

```bash
./scripts/kind-up.sh            # cluster with Calico (enforces NetworkPolicy), ingress, metrics-server, registry
echo "127.0.0.1 idea.local" | sudo tee -a /etc/hosts     # Windows: C:\Windows\System32\drivers\etc\hosts
cp .env.example .env            # fill in secrets
./scripts/deploy.sh dev         # secrets, config, data, images, workloads, ingress, network policy
./scripts/smoke_test.sh         # needs idea.local to resolve
```

UI: http://idea.local . API: http://idea.local/api . Namespace: `idea-validator`.

Useful commands:

```bash
kubectl -n idea-validator get pods
kubectl -n idea-validator top pods                          # use for requests/limits (docs/measurements.md)
kubectl -n idea-validator rollout status deploy/gateway
kubectl -n idea-validator rollout undo deploy/gateway       # rollback demo
./scripts/netpol-test.sh                                    # non-M5 pod blocked, M5-style pod allowed
```

## CI / CD

* **GitHub Actions** (`.github/workflows/pr-checks.yml`) on every PR: gateway and UI lint + tests, Python lint/types/tests,
  retrieval gate (`eval/retrieval`), Docker build + Trivy for every `services/*/Dockerfile`, manifest validation.
  Make every job a required check on `main`.
* **Jenkins** (`Jenkinsfile`, `infra/jenkins/`): checkout, test, build and tag by commit SHA, push, deploy, smoke test,
  nightly evaluation compared with `eval/baseline.json`. Uses SCM polling (every 2 min). The kubeconfig is a Jenkins credential.

Start Jenkins: `docker compose -f infra/jenkins/docker-compose.yml up -d --build`, open http://localhost:8081,
create a pipeline from SCM pointing at this repo, then add a Secret-file credential `kubeconfig`
(`kind get kubeconfig --internal --name idea > kubeconfig`).

## AgenticOps (M13, `services/agentops`)

| What | How |
|---|---|
| Traces | `POST /trace` (one record per step), `GET /runs/{id}/trace`; JSON lines on a volume |
| Budgets | `POST /budget/check` `{run_id, tokens, pages, steps, cost_usd}` -> `ok` or `stop_and_ask_user`; limits from the `budgets` ConfigMap |
| Replay | `python -m src.replay <run_id>` re-runs a stored run from recorded tool results (no network, no model) |
| Registry | `GET /registry`: versions and hashes of `prompts/` and `rubrics/` files |
| Evaluation | `python -m src.eval_harness` (k8s Job `evaluation`, nightly from Jenkins): confusion matrix, false GOs, behaviour checks |
| Drift | `POST /drift/ingestion` after each ingestion, `GET /drift/report`, `POST /drift/baseline` |
| Dashboard | http://idea.local/agentops/dashboard (cost per verdict, latency per agent, cache hit rate, fallbacks, approvals, blocked injections, drift) |

Run an evaluation on the cluster: `kubectl apply -f k8s/60-jobs.yaml && kubectl -n idea-validator logs -f job/evaluation`
(delete the Job first to re-run: `kubectl -n idea-validator delete job evaluation`). The labelled set in
`services/agentops/eval/labelled.sample.jsonl` is a **sample**; replace it with the team's real set.

## Layout

```
services/gateway   M1 API gateway + M2 (Postgres schema, Redis cache) - TypeScript/Express
services/ui        M1 web UI - React, config read at runtime from /config.json
services/<...>     A and B services (copy docs/templates/service.Dockerfile)
k8s/               manifests          scripts/   cluster, deploy, smoke, netpol, eval check
docs/              contracts, decisions, measurements, AI-usage log
```

## Never commit

`.env`, kubeconfig, API keys, model weights. Secrets are created from `.env` by `scripts/create-secrets.sh`.
