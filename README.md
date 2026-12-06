# Idea Validator

CS4032 Software Construction and Development semester project.

This repository combines the platform scaffold and the Person B
agent and decision-logic services.

## Person B: Agent and Decision Logic

Course project (CS4032 Software Construction and Development): an interactive multi-agent system that
helps a student choose a project. **Discover** proposes ideas that fit a student profile; **Validate**
scores an idea on six dimensions with evidence and returns a verdict (GO / PIVOT / NO-GO /
INSUFFICIENT_EVIDENCE) decided by deterministic code, never by a language model.

> **Status:** Person B modules M8, M9 and M11 are implemented, with M3 orchestrating their pipeline.
> M8 uses mock agents and M9 currently abstains without a real evaluator. See
> `docs/person_b_completion.md` for verified functionality, tests and remaining limitations.

## Repository layout

| Path | Contents |
|---|---|
| `services/tools/` | M5 tool layer: `POST /fetch` with allow-list, robots.txt, cache, sanitiser |
| `services/orchestrator/` | **M3** FastAPI orchestrator connecting M8, M9 and M11 |
| `services/idea_generator/` | **M8** Idea Generator (debate of three agents; **mock agents, no LLM yet**) |
| `services/validation/` | **M9** Validation Agents (rubric-driven scorers, library + health/ready shell) |
| `services/verdict/` | **M11** Verdict Engine (gates, weights, thresholds, confidence, sensitivity, what-if) |
| `config/verdict.yaml` | M11 weights, thresholds, floors, confidence parameters (mostly provisional) |
| `rubrics/validation_rubrics.json` | M9 versioned rubric: six dimensions, anchors 0-5, worked examples |
| `schemas/verdict.schema.json` | JSON Schema generated from the M11 models |
| `tests/contract/` | Cross-service checks for M8 / M9 / M11 (run from the repo root) |
| `docs/` | `ai-usage-log.md`, `decisions/`, `person_b_completion.md` |
| `k8s/`, `jobs/`, `eval/` | placeholders |

The six scoring dimensions, identical in M9 and M11: `demand_pain`, `competition`, `differentiation`,
`feasibility`, `risk`, `learning` (learning = learning and portfolio value, one score). Scores are
numbers 0-5; `null` means the scorer abstained.

## Person B modules

* **M8 Idea Generator** (`services/idea_generator`): Ideator, Gap Analyst and Skeptic debate for at most
  3 rounds; code checks (evidence ids, hours, compute, duplicates) override the agents. **The agents are
  deterministic mocks**; responses carry `mock_agents: true`. Stateless. Details: its README.
* **M9 Validation Agents** (`services/validation`): scorers for the six dimensions. With no evaluator
  connected they **abstain** (score `null`); they never invent scores or evidence ids. An evaluator is
  any callable returning a `ScoreResult`. `to_m11_scores()` projects results to the M11 `scores` object.
  Only `/health` and `/ready` are served over HTTP; there is no scoring endpoint yet.
* **M11 Verdict Engine** (`services/verdict`): plain code, no LLM. Four ordered gates (evidence,
  feasibility, risk, duplicate), weighted score, confidence, sensitivity (STABLE/BORDERLINE) and what-if.
  Details and request examples: its README.

## Install and test (one service at a time)

Every service has a top-level package named `src`, so run each service's tests separately. Python 3.12.
Run M3 tests from the repository root with `PYTHONPATH` set as shown below.

```bash
python -m venv .venv && source .venv/bin/activate
for s in tools validation verdict idea_generator; do pip install -r services/$s/requirements-dev.txt; done
pip install -r services/orchestrator/requirements.txt

(cd services/tools          && python -m pytest -q)
(cd services/validation     && python -m pytest -q)
(cd services/verdict        && python -m pytest -q)
(cd services/idea_generator && python -m pytest -q)
PYTHONPATH="$PWD" python -m pytest -q services/orchestrator/tests
PYTHONPATH="$PWD" python -m pytest -q tests/contract
```
Verdict also has `ruff check .` and `mypy src` (see its README). No test needs network, Redis, Postgres or an LLM.

## Run a service

M3 orchestrator (run from the repository root):

```bash
uvicorn services.orchestrator.src.main:app --host 0.0.0.0 --port 8000
```


```bash
cd services/idea_generator && uvicorn src.main:app --port 8000
cd services/verdict        && uvicorn src.main:app --port 8000     # reads ../../config/verdict.yaml
cd services/validation     && uvicorn src.main:app --port 8000     # reads ../../rubrics/validation_rubrics.json
cd services/tools          && uvicorn src.main:app --port 8000
```

## Endpoints

| Service | Endpoints |
|---|---|
| orchestrator (M3) | `GET /health`, `POST /validate` |
| tools (M5) | `GET /health`, `GET /ready`, `POST /fetch` |
| idea_generator (M8) | `GET /health`, `GET /ready`, `POST /generate` |
| validation (M9) | `GET /health`, `GET /ready` (503 if the rubric file cannot be loaded) |
| verdict (M11) | `GET /health`, `GET /ready`, `POST /verdict`, `POST /whatif` |

## Docker

One image per service, build context = the service folder:

```bash
docker build -t idea-generator:dev services/idea_generator
docker build -t verdict:dev        services/verdict
docker build -t validation:dev     services/validation
docker build -t tools:dev          services/tools

docker run --rm -p 8000:8000 idea-generator:dev
docker run --rm -p 8000:8000 -v "$PWD/config/verdict.yaml:/app/config/verdict.yaml:ro" verdict:dev
docker run --rm -p 8000:8000 -v "$PWD/rubrics/validation_rubrics.json:/app/rubrics/validation_rubrics.json:ro" validation:dev
curl localhost:8000/health && curl localhost:8000/ready
```
The M11 config and the M9 rubric live outside the service build contexts, so they are **mounted**, not
baked in (in Kubernetes: ConfigMaps). Without the config mount, the verdict container exits at startup
by design; without the rubric mount, validation stays alive but `/ready` returns 503.
**Verification note:** M3, M8 and M11 Docker integration was previously exercised locally. The new M9 Dockerfile still needs its own image build and container verification. See `docs/person_b_completion.md`.

## Environment

See `.env.example`. `VERDICT_CONFIG` (M11 config path), `VALIDATION_RUBRICS` (M9 rubric path),
`M8_AGENT_MODE` (only `mock` exists), `TOOLS_URL`, `GITHUB_TOKEN`, `PRODUCTHUNT_TOKEN`,
`POSTGRES_PASSWORD`. Never commit real keys.

## Current limitations

* M8 agents are mocks; no LLM is connected. M9 has no evaluator, so it only abstains until M10 or a
  hosted model is wired in.
* M3 connects M8 generation, M9 evidence-grounded scoring and M11 verdict evaluation. M9 has no real evaluator yet, so scores abstain until one is integrated.
* The gateway/UI, knowledge base (M6/M7), student-profile service and other team modules remain outside this completed Person B pipeline.
* M11 numbers marked `[PROVISIONAL]` in `config/verdict.yaml` are not team-approved; the others are the
  course starting values and still need tuning on a labelled set.
* Docker images, Kubernetes manifests and CI workflows for these services are untested/absent.

---

## Platform: Gateway, UI, Deployment and AgenticOps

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
services/agentops  M13 AgenticOps - FastAPI (traces, budgets, replay, registry, eval, drift, dashboard)
services/scouts    A: source connectors (Hacker News, dev.to)       services/kb   A: card store, hybrid search (RRF)
services/tools     B: tool layer (allow-list policy, sanitiser)      services/validation  B: evidence checks and dimension scorers
jobs/ingestion     A: ingestion + embedding jobs                     eval/retrieval  A: recall@5 gate with baseline
k8s/               manifests          scripts/   cluster, deploy, smoke, netpol, eval check
docs/              contracts, decisions, measurements, AI-usage log
```

## Contribution

Git author names in this repo: `Asifa Minahil` (Person A), `Minah` (Mina Hassan, Person B) and `ManahilAftab` (Manahil Aftab, Person C).

| Person | Name | Owned modules | Evidence in the repo |
|---|---|---|---|
| A: Data and ML | Asifa Minahil | scouts, ingestion, kb (hybrid search), retrieval eval gate | `services/scouts`, `jobs/ingestion`, `services/kb`, `eval/retrieval` |
| B: Agents and decision logic | Mina Hassan | validation agents, tool layer, policy and sanitiser | `services/validation`, `services/tools` |
| C: Product and platform | Manahil Aftab | M1 UI and gateway, M2 profile/session/cache, M13 AgenticOps, M14 platform | `services/gateway`, `services/ui`, `services/agentops`, `k8s/`, `.github/`, `Jenkinsfile`, `infra/jenkins`, `scripts/`, `docs/` |

## Current limits (read before demoing)

* The orchestrator and verdict engine are **stand-ins** in the gateway (`ORCHESTRATOR_URL` is empty). Latency and cost figures
  on the AgenticOps dashboard come from these stand-ins, not from real model calls.
* `services/agentops/eval/labelled.sample.jsonl` is a 6-item **sample** and `eval/baseline.json` is a placeholder; the nightly
  comparison is only meaningful once the team's real labelled set and engine are in.
* `services/kb`, `services/scouts` and `services/validation` do not have a Dockerfile or manifest yet, so they are tested in CI
  but not deployed on the cluster.
* Load-test numbers in `docs/measurements.md` were taken on a single-laptop kind cluster.

## Never commit

`.env`, kubeconfig, API keys, model weights. Secrets are created from `.env` by `scripts/create-secrets.sh`.
