import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { VerdictCard } from "./VerdictCard";
import type { Verdict } from "./api";

const base: Verdict = {
  verdict: "GO",
  stability: "BORDERLINE",
  score: 70.5,
  confidence: 0.74,
  gates: { evidence: "pass", feasibility: "pass", risk: "pass", duplicate: "pass" },
  weights: { demand_pain: 15, competition: 15, differentiation: 15, feasibility: 25, risk: 10, learning: 20 },
  thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
  scores: [
    { dimension: "demand_pain", score: 3.5, confidence: 0.7, evidence_ids: ["card_1#c0"], reason: "r" },
    { dimension: "competition", score: 2, confidence: 0.6, evidence_ids: [], reason: "r" },
  ],
  weakest_dimension: "competition",
  what_would_make_go: [{ change: "Narrow the segment", new_score: 73.5, new_verdict: "GO" }],
  sensitivity: { runs: 14, flipped: 3 },
};

describe("VerdictCard", () => {
  it("shows verdict, stability, score, gates and evidence ids", () => {
    render(<VerdictCard verdict={base} ideaId="i1" />);
    expect(screen.getByTestId("verdict-badge")).toHaveTextContent("GO");
    expect(screen.getByText("BORDERLINE")).toBeInTheDocument();
    expect(screen.getByText(/Score 70.5/)).toBeInTheDocument();
    expect(screen.getByText("card_1#c0")).toBeInTheDocument();
    expect(screen.getByText("evidence: pass")).toBeInTheDocument();
  });

  it("marks a score without evidence as abstained", () => {
    render(<VerdictCard verdict={base} ideaId="i1" />);
    expect(screen.getByText("abstained")).toBeInTheDocument();
  });

  it("offers what-would-make-GO and a Challenge button per dimension", () => {
    render(<VerdictCard verdict={base} ideaId="i1" />);
    expect(screen.getByText(/Narrow the segment/)).toBeInTheDocument();
    expect(screen.getAllByText("Challenge")).toHaveLength(2);
  });

  it("explains INSUFFICIENT EVIDENCE and hides what-would-make-GO", () => {
    const v: Verdict = { ...base, verdict: "INSUFFICIENT_EVIDENCE", gates: { ...base.gates, evidence: "fail: 1 source, 1 platform" }, missing: ["a second platform"] };
    render(<VerdictCard verdict={v} ideaId="i1" />);
    expect(screen.getByTestId("insufficient-explanation")).toHaveTextContent("a second platform");
    expect(screen.queryByText(/What would make this GO/)).not.toBeInTheDocument();
  });
});
