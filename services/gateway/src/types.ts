export type Goal = "startup" | "portfolio" | "course_project";

export interface Profile {
  user_id: string;
  skills: string[];
  hours_per_week: number;
  weeks_available: number;
  team_size: number;
  compute: "laptop" | "free_gpu" | "paid";
  goal: Goal;
  interests: string[];
  version: number;
}

export interface ProgressEvent {
  type: string;
  agent?: string;
  tool?: string;
  detail?: string;
  tokens?: number;
  cost_usd?: number;
  latency_ms?: number;
  cache_hit?: boolean;
  spent_usd?: number;
  budget_usd?: number;
  approval?: { approval_id: string; action: string; est_cost_usd: number };
  question?: { question_id: string; text: string };
  ts?: string;
  [k: string]: unknown;
}

export interface DimensionScore {
  dimension: string;
  score: number;
  confidence: number;
  evidence_ids: string[];
  reason: string;
  [k: string]: unknown;
}

export interface Verdict {
  idea_id?: string;
  version?: number;
  run_id?: string;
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
  versions?: Record<string, string>;
  [k: string]: unknown;
}

export interface Run {
  id: string;
  userId: string;
  kind: "discover" | "validate";
  status: "running" | "waiting" | "done" | "error";
  result?: unknown;
  ideaId?: string;
  versionId?: string;
  cacheHit?: boolean;
}

export const DIMENSIONS = [
  "demand_pain",
  "competition",
  "differentiation",
  "feasibility",
  "risk",
  "learning",
] as const;
