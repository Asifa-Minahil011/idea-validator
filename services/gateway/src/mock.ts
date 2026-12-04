// MOCK orchestrator + verdict, used only while ORCHESTRATOR_URL is empty.
// Replace by Person B's real services; the gateway code does not change.
import { createHash } from "crypto";
import { DIMENSIONS, DimensionScore, Profile, Verdict } from "./types";

export const PRESETS: Record<string, Record<string, number>> = {
  startup: { demand_pain: 25, competition: 20, differentiation: 20, feasibility: 15, risk: 15, learning: 5 },
  portfolio: { demand_pain: 15, competition: 15, differentiation: 15, feasibility: 25, risk: 10, learning: 20 },
  course_project: { demand_pain: 10, competition: 10, differentiation: 15, feasibility: 35, risk: 10, learning: 20 },
};

export const THRESHOLDS = { T_go: 70, T_no: 50, floor: 1.5 };

/** sum(weight x score) scaled to 0-100 (weights add to 100, scores are 0-5). */
export function weightedScore(scores: Record<string, number>, weights: Record<string, number>): number {
  let sum = 0;
  for (const d of DIMENSIONS) sum += (weights[d] ?? 0) * (scores[d] ?? 0);
  return Math.round((sum / 5) * 10) / 10;
}

function seeded(text: string, i: number): number {
  const h = createHash("sha256").update(text + i).digest();
  return h[0] / 255;
}

/** MOCK: an idea containing [thin] simulates the evidence gate failing, so the INSUFFICIENT EVIDENCE card can be shown. */
function thinVerdict(profile: Profile, runId: string, version: number): Verdict {
  const weights = PRESETS[profile.goal] ?? PRESETS.course_project;
  return {
    run_id: runId,
    version,
    verdict: "INSUFFICIENT_EVIDENCE",
    score: 0,
    confidence: 0.3,
    gates: { evidence: "fail: 1 source on 1 platform (need 3 sources on 2+ platforms)", feasibility: "not checked", risk: "not checked", duplicate: "not checked" },
    weights,
    thresholds: THRESHOLDS,
    scores: DIMENSIONS.map((d) => ({ dimension: d, score: 0, confidence: 0.3, evidence_ids: [], reason: "abstained: not enough evidence" })),
    insufficient_reason: "Only 1 source on 1 platform was found for this idea, so the system abstains instead of guessing.",
    missing: ["2 more independent sources", "evidence from a second platform"],
    what_would_make_go: [],
    versions: { engine: "mock@v0", rubrics: "mock", profile_weights: "w-mock" },
    mock: true,
  };
}

export function mockVerdict(idea: string, profile: Profile, runId: string, version = 1, bump: Record<string, number> = {}): Verdict {
  if (idea.includes("[thin]")) return thinVerdict(profile, runId, version);
  const weights = PRESETS[profile.goal] ?? PRESETS.course_project;
  const raw: Record<string, number> = {};
  const scores: DimensionScore[] = DIMENSIONS.map((d, i) => {
    const s = Math.min(5, Math.max(0, Math.round((1 + seeded(idea, i) * 4 + (bump[d] ?? 0)) * 2) / 2));
    raw[d] = s;
    return {
      dimension: d,
      score: s,
      confidence: 0.6 + Math.round(seeded(idea, i + 10) * 30) / 100,
      evidence_ids: [`mock_card_${i}#c0`, `mock_card_${i + 7}#c1`],
      reason: `MOCK reason for ${d}`,
      rubric_version: `${d}@v1`,
      model: "mock",
    };
  });
  const score = weightedScore(raw, weights);
  const weakest = [...DIMENSIONS].sort((a, b) => raw[a] - raw[b])[0];
  const floorBreach = DIMENSIONS.slice(0, 5).some((d) => raw[d] < THRESHOLDS.floor);
  const confidence = Math.round((scores.reduce((a, s) => a + s.confidence, 0) / 6) * 100) / 100;
  let verdict: Verdict["verdict"];
  if (confidence < 0.5) verdict = "INSUFFICIENT_EVIDENCE";
  else if (score >= THRESHOLDS.T_go && !floorBreach) verdict = "GO";
  else if (score >= THRESHOLDS.T_no) verdict = "PIVOT";
  else verdict = "NO-GO";
  return {
    run_id: runId,
    version,
    verdict,
    stability: Math.abs(score - THRESHOLDS.T_go) < 2 ? "BORDERLINE" : "STABLE",
    score,
    confidence,
    gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" },
    weights,
    thresholds: THRESHOLDS,
    scores,
    weakest_dimension: weakest,
    what_would_make_go: [
      { change: `Improve ${weakest} by 1 point`, new_score: weightedScore({ ...raw, [weakest]: raw[weakest] + 1 }, weights), new_verdict: "see engine" },
    ],
    sensitivity: { runs: 14, flipped: 0 },
    versions: { engine: "mock@v0", rubrics: "mock", profile_weights: "w-mock" },
    mock: true,
  };
}
