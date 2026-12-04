import { FormEvent, useEffect, useState } from "react";
import { api, ApiError, hasToken, Profile, setToken } from "./api";
import { RunPanel } from "./RunPanel";
import { VerdictCard } from "./VerdictCard";
import type { Verdict } from "./api";

type Tab = "profile" | "discover" | "validate" | "history";

function Auth({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setErr("");
    try {
      const r = await api<{ token: string }>(`/auth/${mode}`, "POST", { email, password });
      setToken(r.token);
      onDone();
    } catch (x) {
      setErr(x instanceof ApiError ? x.message : "network error");
    }
  }

  return (
    <form className="card narrow" onSubmit={submit}>
      <h2>{mode === "login" ? "Log in" : "Create account"}</h2>
      <label>
        Email
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <label>
        Password (8+ characters)
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} minLength={8} required />
      </label>
      {err && <p className="error" role="alert">{err}</p>}
      <button type="submit">{mode === "login" ? "Log in" : "Register"}</button>
      <button type="button" className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
        {mode === "login" ? "Need an account?" : "Have an account?"}
      </button>
    </form>
  );
}

function ProfilePage() {
  const [p, setP] = useState<Profile | null>(null);
  // Keep the raw text while typing so commas and spaces are not stripped; parse on save.
  const [skillsText, setSkillsText] = useState("");
  const [interestsText, setInterestsText] = useState("");
  const [msg, setMsg] = useState("");
  useEffect(() => {
    api<Profile>("/profile").then((r) => {
      setP(r);
      setSkillsText(r.skills.join(", "));
      setInterestsText(r.interests.join(", "));
    });
  }, []);
  if (!p) return <p>Loading…</p>;
  const list = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      const saved = await api<Profile>("/profile", "PUT", {
        ...p,
        skills: list(skillsText),
        interests: list(interestsText),
        version: undefined,
        user_id: undefined,
      });
      setP(saved);
      setSkillsText(saved.skills.join(", "));
      setInterestsText(saved.interests.join(", "));
      setMsg("Saved. Cached verdicts for the old profile will not be reused.");
    } catch (x) {
      setMsg((x as Error).message);
    }
  }

  return (
    <form className="card narrow" onSubmit={save}>
      <h2>Your profile</h2>
      <label>
        Skills (comma separated)
        <input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
      </label>
      <label>
        Hours per week
        <input type="number" min={1} max={100} value={p.hours_per_week} onChange={(e) => setP({ ...p, hours_per_week: +e.target.value })} />
      </label>
      <label>
        Weeks available
        <input type="number" min={1} max={104} value={p.weeks_available} onChange={(e) => setP({ ...p, weeks_available: +e.target.value })} />
      </label>
      <label>
        Team size
        <input type="number" min={1} max={20} value={p.team_size} onChange={(e) => setP({ ...p, team_size: +e.target.value })} />
      </label>
      <label>
        Compute
        <select value={p.compute} onChange={(e) => setP({ ...p, compute: e.target.value as Profile["compute"] })}>
          <option value="laptop">laptop</option>
          <option value="free_gpu">free GPU</option>
          <option value="paid">paid</option>
        </select>
      </label>
      <label>
        Goal
        <select value={p.goal} onChange={(e) => setP({ ...p, goal: e.target.value as Profile["goal"] })}>
          <option value="startup">startup</option>
          <option value="portfolio">portfolio</option>
          <option value="course_project">course project</option>
        </select>
      </label>
      <label>
        Interests (comma separated)
        <input value={interestsText} onChange={(e) => setInterestsText(e.target.value)} />
      </label>
      <button type="submit">Save profile</button>
      {msg && <p className="note" role="status">{msg}</p>}
      <p className="muted">Profile version {p.version}</p>
    </form>
  );
}

function Discover() {
  const [niche, setNiche] = useState("");
  const [run, setRun] = useState<string | null>(null);
  async function go(e: FormEvent) {
    e.preventDefault();
    setRun(null);
    const r = await api<{ run_id: string }>("/discover", "POST", niche ? { niche } : {});
    setRun(r.run_id);
  }
  return (
    <div>
      <form className="card row" onSubmit={go}>
        <input placeholder="Niche (optional), e.g. education" value={niche} onChange={(e) => setNiche(e.target.value)} />
        <button type="submit">Discover ideas</button>
      </form>
      {run && <RunPanel runId={run} kind="discover" />}
    </div>
  );
}

function Validate() {
  const [idea, setIdea] = useState("");
  const [run, setRun] = useState<{ id: string; idea?: string } | null>(null);
  const [err, setErr] = useState("");
  async function go(e: FormEvent) {
    e.preventDefault();
    setErr("");
    setRun(null);
    try {
      const r = await api<{ run_id: string; idea_id?: string }>("/validate", "POST", { idea });
      setRun({ id: r.run_id, idea: r.idea_id });
    } catch (x) {
      setErr((x as Error).message);
    }
  }
  return (
    <div>
      <form className="card" onSubmit={go}>
        <label>
          Describe your idea (who it is for, what problem it solves)
          <textarea rows={4} value={idea} onChange={(e) => setIdea(e.target.value)} minLength={10} required />
        </label>
        {err && <p className="error" role="alert">{err}</p>}
        <button type="submit">Validate</button>
      </form>
      {run && <RunPanel key={run.id} runId={run.id} ideaId={run.idea} kind="validate" />}
    </div>
  );
}

interface IdeaRow {
  id: string;
  title: string;
  source: string;
  latest?: { verdict: string; score: number; version: number };
}
interface VersionRow {
  version: number;
  text: string;
  verdict?: Verdict;
}
interface Compared {
  a: { id: string; text: string; verdict?: string; score?: number; dimensions: Record<string, number> };
  b: { id: string; text: string; verdict?: string; score?: number; dimensions: Record<string, number> };
}

function History() {
  const [ideas, setIdeas] = useState<IdeaRow[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [versions, setVersions] = useState<VersionRow[]>([]);
  const [sel, setSel] = useState<string[]>([]);
  const [cmp, setCmp] = useState<Compared | null>(null);

  useEffect(() => {
    api<IdeaRow[]>("/ideas").then(setIdeas);
  }, []);

  async function show(id: string) {
    setOpen(id);
    setVersions(await api<VersionRow[]>(`/ideas/${id}/versions`));
  }
  function toggle(id: string) {
    setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id].slice(-2)));
  }
  async function compare() {
    setCmp(await api<Compared>(`/compare?a=${sel[0]}&b=${sel[1]}`));
  }

  const dims = cmp ? Object.keys({ ...cmp.a.dimensions, ...cmp.b.dimensions }) : [];
  return (
    <div>
      <div className="card">
        <h3>Your ideas</h3>
        {!ideas.length && <p className="muted">No ideas yet.</p>}
        {ideas.map((i) => (
          <div key={i.id} className="row hist">
            <input type="checkbox" aria-label={`select ${i.title}`} checked={sel.includes(i.id)} onChange={() => toggle(i.id)} />
            <button className="link" onClick={() => show(i.id)}>
              {i.title}
            </button>
            <span className="muted">{i.source}</span>
            {i.latest && (
              <span>
                {i.latest.verdict} · {i.latest.score} · v{i.latest.version}
              </span>
            )}
          </div>
        ))}
        <button disabled={sel.length !== 2} onClick={compare}>
          Compare selected (2)
        </button>
      </div>

      {cmp && (
        <div className="card">
          <h3>Comparison</h3>
          <table>
            <thead>
              <tr>
                <th>Dimension</th>
                <th>{cmp.a.text.slice(0, 30)}</th>
                <th>{cmp.b.text.slice(0, 30)}</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>Verdict</td>
                <td>{cmp.a.verdict} ({cmp.a.score})</td>
                <td>{cmp.b.verdict} ({cmp.b.score})</td>
              </tr>
              {dims.map((d) => (
                <tr key={d}>
                  <td>{d}</td>
                  <td>{cmp.a.dimensions[d]}</td>
                  <td>{cmp.b.dimensions[d]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {open && (
        <div>
          <h3>Versions</h3>
          {versions.map((v) => (
            <div key={v.version}>
              <p className="muted">
                v{v.version}: {v.text.slice(0, 120)}
              </p>
              {v.verdict && <VerdictCard verdict={v.verdict} ideaId={open} />}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(hasToken());
  const [tab, setTab] = useState<Tab>("profile");
  if (!authed) return <Auth onDone={() => setAuthed(true)} />;
  const tabs: Tab[] = ["profile", "discover", "validate", "history"];
  return (
    <div className="app">
      <nav>
        <b>Idea Validator</b>
        {tabs.map((t) => (
          <button key={t} className={t === tab ? "active" : ""} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
        <button
          className="link"
          onClick={() => {
            setToken("");
            setAuthed(false);
          }}
        >
          log out
        </button>
      </nav>
      <main>
        {tab === "profile" && <ProfilePage />}
        {tab === "discover" && <Discover />}
        {tab === "validate" && <Validate />}
        {tab === "history" && <History />}
      </main>
    </div>
  );
}
