import { useState } from "react";
import { api, Verdict } from "./api";

const LABELS: Record<string, string> = {
  demand_pain: "Demand and pain",
  competition: "Competition",
  differentiation: "Differentiation",
  feasibility: "Feasibility for you",
  risk: "Risk",
  learning: "Learning and portfolio",
};

interface Props {
  verdict: Verdict;
  ideaId?: string;
  onNewVersion?: (v: Verdict) => void;
}

export function VerdictCard({ verdict: v, ideaId, onNewVersion }: Props) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const id = ideaId ?? v.idea_id;

  async function challenge(dimension: string) {
    if (!id) return;
    setBusy(true);
    try {
      const r = await api<{ outcome: string; verdict: Verdict }>(`/ideas/${id}/challenge`, "POST", { claim_id: `${dimension}#claim`, dimension });
      setNote(`Challenge on ${LABELS[dimension] ?? dimension}: ${r.outcome}`);
      onNewVersion?.(r.verdict);
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function whatIf(change: string) {
    if (!id) return;
    setBusy(true);
    try {
      const nv = await api<Verdict>(`/ideas/${id}/whatif`, "POST", { change, dimension: v.weakest_dimension });
      setNote(`Applied. Version ${nv.version} computed by the engine.`);
      onNewVersion?.(nv);
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const insufficient = v.verdict === "INSUFFICIENT_EVIDENCE";
  const failedGates = Object.entries(v.gates ?? {}).filter(([, s]) => s.startsWith("fail"));

  return (
    <div className="card" data-testid="verdict-card">
      <div className="row">
        <span className={`badge ${v.verdict.toLowerCase().replace("_", "-")}`} data-testid="verdict-badge">
          {v.verdict.replace("_", " ")}
        </span>
        {v.stability && <span className={`pill ${v.stability.toLowerCase()}`}>{v.stability}</span>}
        {v.version && <span className="pill">v{v.version}</span>}
        {v.cache_hit && <span className="pill cache">cache hit</span>}
        {v.mock && <span className="pill warn">mock engine</span>}
      </div>
      <p className="big">
        Score {v.score} / 100 <span className="muted">· confidence {v.confidence}</span>
      </p>
      <p className="muted">
        GO needs {v.thresholds.T_go}+, NO-GO below {v.thresholds.T_no}, floor {v.thresholds.floor} per dimension.
      </p>

      {insufficient && (
        <div className="explain" data-testid="insufficient-explanation">
          <b>Why there is no verdict.</b> The system abstains instead of guessing.
          <ul>
            {failedGates.map(([g, s]) => (
              <li key={g}>
                Gate <b>{g}</b>: {s}
              </li>
            ))}
            {v.insufficient_reason && <li>{v.insufficient_reason}</li>}
            {(v.missing ?? []).map((m) => (
              <li key={m}>Missing: {m}</li>
            ))}
            {!failedGates.length && !v.insufficient_reason && <li>Overall confidence {v.confidence} is below 0.5.</li>}
          </ul>
        </div>
      )}

      <h4>Gates</h4>
      <div className="row">
        {Object.entries(v.gates ?? {}).map(([g, s]) => (
          <span key={g} className={`pill ${s === "pass" ? "ok" : s.startsWith("fail") ? "bad" : ""}`}>
            {g}: {s}
          </span>
        ))}
      </div>

      <h4>Six scores</h4>
      <table>
        <thead>
          <tr>
            <th>Dimension</th>
            <th>Score</th>
            <th>Weight</th>
            <th>Conf.</th>
            <th>Evidence</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {v.scores.map((s) => (
            <tr key={s.dimension} className={v.weakest_dimension === s.dimension ? "weak" : ""}>
              <td title={s.reason}>{LABELS[s.dimension] ?? s.dimension}</td>
              <td>{s.score}</td>
              <td>{v.weights?.[s.dimension] ?? "-"}</td>
              <td>{s.confidence}</td>
              <td>
                {s.evidence_ids.length ? (
                  s.evidence_ids.map((e) => (
                    <code key={e} className="ev">
                      {e}
                    </code>
                  ))
                ) : (
                  <span className="muted">abstained</span>
                )}
              </td>
              <td>
                <button disabled={busy || !id} onClick={() => challenge(s.dimension)}>
                  Challenge
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {v.sensitivity && (
        <p className="muted">
          Sensitivity: {v.sensitivity.flipped} of {v.sensitivity.runs} perturbed runs flipped the verdict.
        </p>
      )}

      {!!v.what_would_make_go?.length && !insufficient && (
        <>
          <h4>What would make this GO?</h4>
          {v.what_would_make_go.map((w) => (
            <div key={w.change} className="row">
              <span>
                {w.change} → {w.new_score} ({w.new_verdict})
              </span>
              <button disabled={busy || !id} onClick={() => whatIf(w.change)}>
                Apply
              </button>
            </div>
          ))}
        </>
      )}
      {note && <p className="note" role="status">{note}</p>}
    </div>
  );
}
