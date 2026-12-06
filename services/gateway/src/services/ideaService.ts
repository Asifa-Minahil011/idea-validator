import { config } from "../config";
import { mockVerdict } from "../mock";
import { ideasRepo } from "../repositories/ideas";
import { profilesRepo } from "../repositories/users";
import { DIMENSIONS, Verdict } from "../types";

async function callOrchestrator(path: string, body: unknown): Promise<Verdict> {
  const r = await fetch(`${config.orchestratorUrl}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`orchestrator ${path} ${r.status}`);
  return (await r.json()) as Verdict;
}

/** Create version N+1 of an idea with a change applied, and store its verdict. */
export async function whatIf(userId: string, ideaId: string, change: string, dimension?: string): Promise<Verdict> {
  const cur = await ideasRepo.latestVerdict(userId, ideaId);
  if (!cur) throw new Error("idea not found");
  const profile = (await profilesRepo.get(userId))!;
  const newText = `${cur.text}\n[change v${cur.version + 1}] ${change}`;
  const ver = await ideasRepo.addVersion(ideaId, newText);
  const verdict = config.orchestratorUrl
    ? await callOrchestrator("/whatif", { idea_id: ideaId, version: cur.version, change })
    : mockVerdict(newText, profile, `whatif_${ver.version}`, ver.version, {
        [dimension ?? cur.verdict?.weakest_dimension ?? DIMENSIONS[0]]: 1,
      });
  verdict.idea_id = ideaId;
  verdict.version = ver.version;
  await ideasRepo.saveVerdict(ver.id, String(verdict.run_id ?? `whatif_${ver.version}`), verdict);
  return verdict;
}

/** Challenge one claim. Accepted objections lower the score by 0.5 and confidence by 0.1 (done by the engine). */
export async function challenge(userId: string, ideaId: string, claimId: string, dimension: string): Promise<{ outcome: string; verdict: Verdict }> {
  const cur = await ideasRepo.latestVerdict(userId, ideaId);
  if (!cur) throw new Error("idea not found");
  if (config.orchestratorUrl) {
    const verdict = await callOrchestrator("/challenge", { idea_id: ideaId, version: cur.version, claim_id: claimId });
    return { outcome: String((verdict as { challenge_outcome?: string }).challenge_outcome ?? "checked"), verdict };
  }
  const profile = (await profilesRepo.get(userId))!;
  const verdict = mockVerdict(cur.text, profile, `challenge_${Date.now()}`, cur.version, { [dimension]: -0.5 });
  return { outcome: "accepted: score lowered by 0.5, confidence by 0.1 (MOCK)", verdict };
}

export async function compare(userId: string, a: string, b: string) {
  const [va, vb] = await Promise.all([ideasRepo.latestVerdict(userId, a), ideasRepo.latestVerdict(userId, b)]);
  if (!va || !vb) throw new Error("idea not found");
  const pick = (v?: Verdict) => Object.fromEntries((v?.scores ?? []).map((s) => [s.dimension, s.score]));
  return {
    a: { id: a, text: va.text, verdict: va.verdict?.verdict, score: va.verdict?.score, dimensions: pick(va.verdict) },
    b: { id: b, text: vb.text, verdict: vb.verdict?.verdict, score: vb.verdict?.score, dimensions: pick(vb.verdict) },
  };
}
