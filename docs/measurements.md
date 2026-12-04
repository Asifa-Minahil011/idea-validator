# How requests and limits were measured

The report must say how, not just give numbers. Fill the table from real runs.

1. Deploy with generous limits. Metrics server is installed by `scripts/kind-up.sh`.
2. Idle: `kubectl -n idea-validator top pods` after 2 minutes. Note CPU and memory.
3. Load: `hey -z 60s -c 20 http://idea.local/api/health` (or `ab`) and a few validate runs. Run `kubectl top pods` every 10 s during the test and keep the peak.
4. Set **requests** near typical (p50) usage and **limits** at about 1.5-2x the peak memory, and a CPU limit that does not throttle (`kubectl describe pod` shows OOMKilled if memory is too low).
5. Re-run the load test with the new values and check there are no restarts or probe failures.

| Service | Idle CPU / mem | Peak CPU / mem | Request | Limit |
|---|---|---|---|---|
| gateway | | | 100m / 128Mi | 500m / 384Mi |
| ui | | | 20m / 32Mi | 200m / 128Mi |
| postgres | | | 100m / 256Mi | 1000m / 1Gi |
| redis | | | 50m / 64Mi | 300m / 256Mi |
| (A and B services) | | | | |

Starting values in the manifests are guesses until this table is filled.
