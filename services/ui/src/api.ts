// The API address is read at runtime from /config.json, never hard-coded into the build.
let base = "";
let token = "";
try {
  token = localStorage.getItem("token") ?? "";
} catch {
  /* storage unavailable */
}

export async function initApi(): Promise<void> {
  const r = await fetch("/config.json", { cache: "no-store" });
  base = ((await r.json()) as { apiBaseUrl: string }).apiBaseUrl.replace(/\/$/, "");
}

export const apiBase = () => base;
export const hasToken = () => !!token;
export function setToken(t: string) {
  token = t;
  try {
    t ? localStorage.setItem("token", t) : localStorage.removeItem("token");
  } catch {
    /* ignore */
  }
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const r = await fetch(base + path, {
    method,
    headers: { "content-type": "application/json", ...(token ? { authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(r.status, (data as { error?: string }).error ?? `HTTP ${r.status}`);
  return data as T;
}

export function openEvents(runId: string, onEvent: (e: ProgressEvent) => void, onEnd: () => void): () => void {
  const es = new EventSource(`${base}/runs/${runId}/events?token=${encodeURIComponent(token)}`);
  es.onmessage = (m) => onEvent(JSON.parse(m.data) as ProgressEvent);
  es.addEventListener("end", () => {
    es.close();
    onEnd();
  });
  es.onerror = () => {
    /* browser retries automatically; server replays past events */
  };
  return () => es.close();
}

export interface Profile {
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: "laptop" | "free_gpu" | "paid";
  goal: "startup" | "portfolio" | "course_project";
  interests: string[];
  version?: number;
}

export interface ProgressEvent {
  type: string;
  agent?: string;
  tool?: string;
  detail?: string;
  cost_usd?: number;
  spent_usd?: number;
  budget_usd?: number;
  tokens?: number;
  cache_hit?: boolean;
  approval?: { approval_id: string; action: string; est_cost_usd: number };
  question?: { question_id: string; text: string };
  ts?: string;
}

export interface DimensionScore {
  dimension: string;
  score: number;
  confidence: number;
  evidence_ids: string[];
  reason: string;
}

export interface Verdict {
  idea_id?: string;
  version?: number;
  verdict: "GO" | "PIVOT" | "NO-GO" | "INSUFFICIENT_EVIDENCE";
  stability?: "STABLE" | "BORDERLINE";
  score: number;
  confidence: number;
  gates: Record<string, string>;
  weights: Record<string, number>;
  thresholds: { T_go: number; T_no: number; floor: number };
  scores: DimensionScore[];
  weakest_dimension?: string;
  what_would_make_go?: { change: string; new_score: number; new_verdict: string }[];
  sensitivity?: { runs: number; flipped: number };
  insufficient_reason?: string;
  missing?: string[];
  cache_hit?: boolean;
  mock?: boolean;
  versions?: Record<string, string>;
}
