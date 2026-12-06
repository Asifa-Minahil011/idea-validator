# How requests and limits were measured

The report must say how, not just give numbers. Fill the table from real runs.

1. Deploy with generous limits. Metrics server is installed by `scripts/kind-up.sh`.
2. Idle: `kubectl -n idea-validator top pods` after 2 minutes. Note CPU and memory.
3. Load: `hey -z 60s -c 20 http://idea.local/api/health` (or `ab`) and a few validate runs. Run `kubectl top pods` every 10 s during the test and keep the peak.
4. Set **requests** near typical (p50) usage and **limits** at about 1.5-2x the peak memory, and a CPU limit that does not throttle (`kubectl describe pod` shows OOMKilled if memory is too low).
5. Re-run the load test with the new values and check there are no restarts or probe failures.

| Service | Idle CPU / mem | Peak CPU / mem (per pod) | Request | Limit |
|---|---|---|---|---|
| gateway | 10m / 21Mi | 257m / 35Mi | 100m / 64Mi | 500m / 192Mi |
| ui | 1m / 9Mi | 1m / 9Mi | 10m / 16Mi | 100m / 64Mi |
| postgres | 25m / 31Mi | 51m / 78Mi | 50m / 128Mi | 500m / 512Mi |
| redis | 15m / 4Mi | 14m / 5Mi | 20m / 16Mi | 200m / 64Mi |
| agentops | 7m / 41Mi | 38m / 45Mi | 25m / 64Mi | 250m / 128Mi |
| (A and B services) | | | | |

## Load test (2026-12-05)

90 seconds, 40 parallel clients, each looping `GET /api/profile` and `POST /api/validate` (mock agents), against two to five gateway pods.
`kubectl top` samples were taken at 50 s and 80 s into the run.

| Moment | Gateway pods | CPU per gateway pod | HPA |
|---|---|---|---|
| Idle | 2 | about 10m | 2 replicas |
| 50 s into load | 4 | 221m to 257m (about 2.2 to 2.6x request) | scaling out |
| 80 s into load | 5 | 44m to 132m | 79% against a 60% target, 5 replicas |
| Peak memory | | 35Mi per pod | no OOM, no restarts |

What this means:
- Gateway CPU request stays at 100m. The HPA compares usage to the request, so 100m makes the autoscaler react to real load; the 500m limit was never reached (peak 257m), so no throttling.
- Gateway memory peaked at 35Mi, so the first guess of 128Mi request / 384Mi limit was wasted. New values: 64Mi request, 192Mi limit (about 5x peak, room for GC and larger payloads).
- Postgres peaked at 78Mi; limit 512Mi leaves room for pgvector index builds once A's cards are loaded. Re-measure after the real data load.
- Redis and ui use almost nothing at this scale; limits are small on purpose so a leak is caught early.

Known limits of this measurement:
- Agents are mocks (about 500 ms sleep each), so CPU per verdict is much lower than with real LLM calls; the real services from A and B must be re-measured.
- `kubectl top` samples lag by about 15 to 30 s; peaks may be higher than shown.
- Single laptop (kind); the numbers show shape, not production sizing.
