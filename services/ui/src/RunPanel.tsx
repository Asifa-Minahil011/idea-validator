import { useEffect, useRef, useState } from "react";
import { api, openEvents, ProgressEvent, Verdict } from "./api";
import { VerdictCard } from "./VerdictCard";

interface DiscoverResult {
  ideas: { title: string; reason: string; verdict: Verdict }[];
}

export function RunPanel({ runId, ideaId, kind }: { runId: string; ideaId?: string; kind: "discover" | "validate" }) {
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [result, setResult] = useState<unknown>(null);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  const [pending, setPending] = useState<ProgressEvent | null>(null);
  const seen = useRef(0);

  useEffect(() => {
    setEvents([]);
    setResult(null);
    setVerdict(null);
    setPending(null);
    const close = openEvents(
      runId,
      (e) => {
        seen.current += 1;
        setEvents((p) => [...p, e]);
        if (e.type === "approval_request") setPending(e);
      },
      async () => {
        const r = await api<{ result: unknown }>(`/runs/${runId}`);
        setResult(r.result);
        if (kind === "validate") setVerdict(r.result as Verdict);
      },
    );
    return close;
  }, [runId, kind]);

  async function decide(decision: "approve" | "decline") {
    await api(`/runs/${runId}/approve`, "POST", { decision });
    setPending(null);
  }

  const last = [...events].reverse().find((e) => e.spent_usd !== undefined);
  const spent = last?.spent_usd ?? 0;
  const budget = last?.budget_usd ?? 0;

  return (
    <div>
      <div className="card" data-testid="progress">
        <h3>Live agent progress</h3>
        {budget > 0 && (
          <div className="spend">
            <div className="bar">
              <div style={{ width: `${Math.min(100, (spent / budget) * 100)}%` }} />
            </div>
            <span className="muted">
              spend ${spent.toFixed(4)} of ${budget.toFixed(2)} budget
            </span>
          </div>
        )}
        <ul className="events">
          {events
            .filter((e) => e.type !== "done")
            .map((e, i) => (
              <li key={i} className={e.type}>
                <code>{e.agent ?? "system"}</code> <span className="muted">{e.type}</span>
                {e.tool && <code className="ev">{e.tool}</code>} {e.detail}
              </li>
            ))}
        </ul>
        {pending?.approval && (
          <div className="approval" role="alertdialog" aria-label="approval required">
            <b>Approval needed.</b> {pending.detail}. Estimated cost <b>${pending.approval.est_cost_usd.toFixed(2)}</b> would go over the budget.
            <div className="row">
              <button onClick={() => decide("approve")}>Approve</button>
              <button className="secondary" onClick={() => decide("decline")}>
                Decline
              </button>
            </div>
          </div>
        )}
      </div>

      {kind === "validate" && verdict && <VerdictCard verdict={verdict} ideaId={ideaId} onNewVersion={setVerdict} />}

      {kind === "discover" && !!result && (
        <div>
          <h3>Ranked ideas</h3>
          {(result as DiscoverResult).ideas.map((it, i) => (
            <div key={it.title} className="card idea" onClick={() => setPicked(i)}>
              <div className="row">
                <b>
                  {i + 1}. {it.title}
                </b>
                <span className={`badge ${it.verdict.verdict.toLowerCase().replace("_", "-")}`}>{it.verdict.verdict.replace("_", " ")}</span>
                <span className="muted">score {it.verdict.score}</span>
              </div>
              <p className="muted">{it.reason}</p>
              {picked === i && <VerdictCard verdict={it.verdict} ideaId={it.verdict.idea_id} />}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
