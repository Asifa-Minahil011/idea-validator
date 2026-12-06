import client from "prom-client";

export const registry = new client.Registry();
client.collectDefaultMetrics({ register: registry });

export const httpDuration = new client.Histogram({
  name: "gateway_http_request_duration_seconds",
  help: "HTTP request duration",
  labelNames: ["method", "route", "status"],
  buckets: [0.01, 0.05, 0.1, 0.3, 1, 3, 10],
  registers: [registry],
});
export const cacheHits = new client.Counter({ name: "cache_hits_total", help: "Cache hits", registers: [registry] });
export const cacheMisses = new client.Counter({ name: "cache_misses_total", help: "Cache misses", registers: [registry] });
export const runsTotal = new client.Counter({
  name: "runs_total",
  help: "Runs started",
  labelNames: ["kind"],
  registers: [registry],
});
export const approvalsTotal = new client.Counter({
  name: "approvals_total",
  help: "Approval decisions",
  labelNames: ["decision"],
  registers: [registry],
});
export const runCostUsd = new client.Counter({ name: "run_cost_usd_total", help: "Reported spend", registers: [registry] });
export const verdictsTotal = new client.Counter({
  name: "verdicts_total",
  help: "Verdicts produced",
  labelNames: ["verdict"],
  registers: [registry],
});
