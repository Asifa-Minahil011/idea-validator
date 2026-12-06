// Fire-and-forget trace writer. Never blocks or throws. Copy the idea into Python for A and B.
const TRACE_URL = process.env.TRACE_URL ?? "";

export interface TraceRecord {
  run_id: string;
  step_id?: number;
  parent_step?: number | null;
  agent: string;
  kind: "tool_call" | "llm_call" | "decision";
  tool?: string;
  input?: unknown;
  output?: unknown;
  tokens_in?: number;
  tokens_out?: number;
  cost_usd?: number;
  latency_ms?: number;
  retries?: number;
  model?: string;
  cache_hit?: boolean;
  fallback?: boolean;
  error?: string | null;
  ts?: string;
}

export function emitTrace(rec: TraceRecord): void {
  const full = { ...rec, ts: rec.ts ?? new Date().toISOString() };
  // Always log JSON lines to stdout so traces exist even if agentops is down.
  console.log(JSON.stringify({ trace: full }));
  if (!TRACE_URL) return;
  fetch(`${TRACE_URL}/trace`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(full),
  }).catch(() => undefined);
}
