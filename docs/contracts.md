# Service contracts (send this to A and B)

All JSON. Every service exposes `GET /health` and `GET /ready`, and a `/metrics` endpoint.
Schemas follow Guide section 2. Internal hostnames are Kubernetes Service names on port 8000.

## Gateway <-> Orchestrator (B)

Gateway calls the orchestrator when `ORCHESTRATOR_URL` is set; otherwise a built-in mock runs.

| Call | Direction | Body |
|---|---|---|
| `POST {orchestrator}/runs` | gateway -> B | `{ run_id, kind: "discover"\|"validate", profile, idea?, niche? }` |
| `POST {orchestrator}/runs/{id}/answer` | gateway -> B | `{ question_id, answer }` |
| `POST {orchestrator}/runs/{id}/approve` | gateway -> B | `{ approval_id, decision: "approve"\|"decline" }` |
| `POST {orchestrator}/challenge` | gateway -> B | `{ idea_id, version, claim_id }` returns new verdict JSON |
| `POST {orchestrator}/whatif` | gateway -> B | `{ idea_id, version, change }` returns new verdict JSON (version + 1) |
| `POST {gateway}/internal/runs/{id}/events` | B -> gateway | progress event (below). Header `x-internal-token`. |
| `POST {gateway}/internal/runs/{id}/result` | B -> gateway | final result (below). Header `x-internal-token`. |

### Progress event

```json
{ "type": "agent_start|tool_call|llm_call|message|question|approval_request|done|error",
  "agent": "demand_scorer", "tool": "search_kb", "detail": "short text",
  "tokens": 812, "cost_usd": 0.0004, "spent_usd": 0.021, "budget_usd": 0.10,
  "approval": { "approval_id": "ap_1", "action": "deep_search", "est_cost_usd": 0.05 },
  "question": { "question_id": "q_1", "text": "How many hours per week?" },
  "ts": "2026-12-05T10:00:00Z" }
```

### Final result

Validate: the verdict JSON from Guide 2.3 (`verdict`, `stability`, `score`, `confidence`, `gates`, `weights`,
`thresholds`, `scores[]`, `weakest_dimension`, `what_would_make_go[]`, `sensitivity`, `versions`).
Discover: `{ "ideas": [ { "title", "reason", "verdict": <verdict JSON> } ] }` ranked.

## Gateway/Orchestrator -> KB (A)

`POST /search` `{ query, filters: { date_from, date_to, source[], niche[] }, k }` ->
`{ items: [ { evidence_id, card_id, quote, source, url, retrieved_at, score } ] }`

## Scorer (A) `POST /score`
In `{ rubric, idea, evidence[] }`, out a dimension score (Guide 2.2).

## Verdict engine (B) `POST /verdict`, `/whatif`
In six scores + profile + config, out verdict JSON.

## Critic (B) `POST /check`
In `{ claims: [ { claim_id, text, evidence_ids } ] }`, out `{ results: [ { claim_id, supported, reason } ] }`.

## Trace (C, M13) `POST /trace`
Body is one trace record (Guide 2.3). Use the client helper in `services/gateway/src/traceClient.ts`
(copy the 15 lines into Python: POST JSON to `$TRACE_URL/trace`, never block on failure).
Budget check: `POST /budget/check` `{ run_id, tokens, pages, steps, cost_usd }` -> `{ ok: bool, remaining }`.

## Ingestion stats (A -> C) for drift reports

After each ingestion, `POST {agentops}/drift/ingestion` with
`{ run_id, source, added, dropped, total_cards, newest_card_date, niche_counts: { "<niche>": n } }`.
