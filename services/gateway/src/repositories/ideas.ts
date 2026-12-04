import { db } from "../db";
import { Verdict } from "../types";

export const ideasRepo = {
  async create(userId: string, title: string, source: "own" | "generated") {
    const r = await db().query("INSERT INTO ideas(user_id,title,source) VALUES ($1,$2,$3) RETURNING id", [userId, title, source]);
    return r.rows[0].id as string;
  },
  async addVersion(ideaId: string, text: string) {
    const r = await db().query(
      `INSERT INTO idea_versions(idea_id, version, text)
       SELECT $1, COALESCE(MAX(version),0)+1, $2 FROM idea_versions WHERE idea_id=$1 RETURNING id, version`,
      [ideaId, text],
    );
    return r.rows[0] as { id: string; version: number };
  },
  async saveVerdict(versionId: string, runId: string, v: Verdict) {
    const r = await db().query(
      `INSERT INTO verdicts(version_id, run_id, verdict, stability, score, confidence, payload)
       VALUES ($1,$2,$3,$4,$5,$6,$7) RETURNING id`,
      [versionId, runId, v.verdict, v.stability ?? null, v.score, v.confidence, JSON.stringify(v)],
    );
    for (const s of v.scores ?? []) {
      await db().query("INSERT INTO dimension_scores(verdict_id, dimension, score, conf, evidence) VALUES ($1,$2,$3,$4,$5)", [
        r.rows[0].id,
        s.dimension,
        s.score,
        s.confidence,
        JSON.stringify(s.evidence_ids ?? []),
      ]);
    }
  },
  async list(userId: string) {
    const r = await db().query(
      `SELECT i.id, i.title, i.source, i.created_at,
              (SELECT row_to_json(x) FROM (
                 SELECT v.verdict, v.score, v.confidence, iv.version FROM verdicts v
                 JOIN idea_versions iv ON iv.id=v.version_id WHERE iv.idea_id=i.id
                 ORDER BY iv.version DESC, v.created_at DESC LIMIT 1) x) AS latest
       FROM ideas i WHERE i.user_id=$1 ORDER BY i.created_at DESC`,
      [userId],
    );
    return r.rows;
  },
  async versions(userId: string, ideaId: string) {
    const r = await db().query(
      `SELECT iv.version, iv.text, iv.created_at, v.payload AS verdict
       FROM idea_versions iv JOIN ideas i ON i.id=iv.idea_id
       LEFT JOIN LATERAL (SELECT payload FROM verdicts WHERE version_id=iv.id ORDER BY created_at DESC LIMIT 1) v ON true
       WHERE i.id=$1 AND i.user_id=$2 ORDER BY iv.version`,
      [ideaId, userId],
    );
    return r.rows;
  },
  async owns(userId: string, ideaId: string) {
    const r = await db().query("SELECT 1 FROM ideas WHERE id=$1 AND user_id=$2", [ideaId, userId]);
    return r.rowCount === 1;
  },
  async latestVerdict(userId: string, ideaId: string): Promise<{ text: string; version: number; verdict: Verdict } | undefined> {
    const rows = await this.versions(userId, ideaId);
    const last = rows[rows.length - 1];
    return last ? { text: last.text, version: last.version, verdict: last.verdict } : undefined;
  },
};
