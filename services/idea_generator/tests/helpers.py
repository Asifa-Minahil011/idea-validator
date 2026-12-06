"""Builders and scripted agents for tests. Scripted agents are NOT mocks of AI quality:
they return exactly what a test tells them to, to exercise the orchestrator's rules."""
from src.models import (
    EvidenceItem,
    GapInput,
    GenerationRequest,
    Idea,
    ResearchBundle,
    SkepticAssessment,
    StudentProfile,
)


def profile(**kw) -> StudentProfile:
    d = {"skills": ["python", "react"], "hours_per_week": 10, "weeks_available": 10, "team_size": 1,
             "compute": "laptop", "goal": "portfolio", "interests": ["education"]}
    d.update(kw)
    return StudentProfile(**d)  # 100 h total, 80 usable


def research(**kw) -> ResearchBundle:
    d = {
        "evidence": [
            EvidenceItem(evidence_id="e1#c0", source="hackernews", quote="exporting notes is tedious"),
            EvidenceItem(evidence_id="e2#c0", source="github", quote="no way to share decks"),
            EvidenceItem(evidence_id="e3#c0", source="producthunt", quote="wish for offline mode"),
        ],
        "gaps": [GapInput(gap_id="g1", niche="education", description="notes export is tedious",
                       evidence_ids=["e1#c0", "e2#c0"])],
        "existing_products": [],
    }
    d.update(kw)
    return ResearchBundle(**d)


def idea(id="idea_1", **kw) -> Idea:
    d = {"id": id, "title": "Lecture slide tracker", "summary": "Track which lecture slides were reviewed",
             "target_user": "university students", "core_features": ["slide checklist", "review reminders", "progress chart"],
             "differentiators": ["works offline on any slide format"], "gap_ids": ["g1"],
             "evidence_ids": ["e1#c0", "e2#c0"], "required_skills": ["python"], "estimated_hours": 56}
    d.update(kw)
    return Idea(**d)


def request(**kw) -> GenerationRequest:
    d = {"profile": profile(), "research": research()}
    d.update(kw)
    return GenerationRequest(**d)


class ScriptedIdeator:
    name, is_mock = "scripted-ideator", False

    def __init__(self, initial, refine=None):
        self.initial, self.refine, self.calls = initial, refine, []

    def generate(self, inp):
        self.calls.append(inp)
        if not inp.tasks:
            return list(self.initial)
        if self.refine is None:
            return [t.idea for t in inp.tasks]  # "refined" without changing anything
        return [r for t in inp.tasks if (r := self.refine(t, inp)) is not None]


class ScriptedGapAnalyst:
    name, is_mock = "scripted-gap-analyst", False

    def __init__(self, findings=None):
        self.findings, self.calls = findings or [], []

    def analyse(self, inp):
        self.calls.append(inp)
        return list(self.findings)


class ScriptedSkeptic:
    name, is_mock = "scripted-skeptic", False

    def __init__(self, fn=None):
        self.fn, self.calls = fn, []

    def assess(self, inp):
        self.calls.append(inp)
        if self.fn:
            return self.fn(inp)
        return [SkepticAssessment(idea_id=i.id, verdict="accept") for i in inp.ideas]


class Boom:
    name, is_mock = "boom", False

    def generate(self, inp): raise RuntimeError("model down")
    def analyse(self, inp): raise RuntimeError("model down")
    def assess(self, inp): raise RuntimeError("model down")
