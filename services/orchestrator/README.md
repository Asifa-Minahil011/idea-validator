# M3 Orchestrator

M3 coordinates the existing M8, M9 and M11 modules without replacing their logic.

## API

- `GET /health`
- `POST /validate` — accepts the M8 `GenerationRequest` contract.

## Configuration

- `M8_URL` (default `http://idea-generator:8000`)
- `VERDICT_URL` (default `http://verdict:8000`)
- `ORCHESTRATOR_TIMEOUT` (default `30` seconds)

## Pipeline

1. Calls M8 `POST /generate`.
2. Converts M8 research and profile data into M9 evidence records.
3. Calls M9 scoring and projection functions directly.
4. Calls M11 `POST /verdict` once for each surviving idea.
5. Returns module outputs, warnings and an ordered progress log.

M9 currently has no connected evaluator. Its abstentions are preserved as null
scores for M11. M8 mock-agent use is explicitly reported. M8 caveats are not
assumed to be verified legal or safety blockers.
