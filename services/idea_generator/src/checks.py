"""Deterministic checks. Pure functions, no agents, no network.

The debate orchestrator runs these on every idea whatever an agent claims, so a
model cannot talk its way past evidence, capacity or duplication rules.
"""
from __future__ import annotations

from .config import DebateConfig
from .models import (
    COMPUTE_RANK,
    DuplicateCheck,
    EffortModel,
    ExistingProduct,
    HoursReport,
    Idea,
    Objection,
    StudentProfile,
)
from .text import jaccard, short, tokens


# ------------------------------------------------------------------ evidence ids
def split_valid_ids(ids: list[str], known: set[str] | dict) -> tuple[list[str], list[str]]:
    """Exact-match validation. Returns (valid, invalid), de-duplicated, order kept."""
    valid: list[str] = []
    invalid: list[str] = []
    for i in ids:
        bucket = valid if i in known else invalid
        if i not in bucket:
            bucket.append(i)
    return valid, invalid


# ------------------------------------------------------------------ hours / resources
def effort_model(cfg: DebateConfig) -> EffortModel:
    return EffortModel(base_hours=cfg.base_hours, hours_per_feature=cfg.hours_per_feature,
                       hours_per_missing_skill=cfg.hours_per_missing_skill)


def usable_hours(profile: StudentProfile, cfg: DebateConfig) -> float:
    return profile.total_hours * cfg.capacity_margin


def missing_skills(idea: Idea, profile: StudentProfile) -> list[str]:
    return [s for s in idea.required_skills if s not in profile.skills]


def hours_report(idea: Idea, profile: StudentProfile, cfg: DebateConfig) -> HoursReport:
    """Effective effort is the larger of the agent's estimate and a heuristic floor, so an
    optimistic agent cannot make a big idea look small."""
    missing = missing_skills(idea, profile)
    floor = effort_model(cfg).estimate(len(idea.core_features), len(missing))
    effective = max(idea.estimated_hours, floor)
    usable = usable_hours(profile, cfg)
    fits = effective <= usable
    return HoursReport(
        agent_estimate=round(idea.estimated_hours, 1), heuristic_floor=round(floor, 1),
        effective=round(effective, 1), capacity_total=round(profile.total_hours, 1),
        usable=round(usable, 1), missing_skills=missing, fits=fits,
        shortfall=0.0 if fits else round(effective - usable, 1))


def compute_ok(idea: Idea, profile: StudentProfile) -> bool:
    return COMPUTE_RANK[idea.compute_needed] <= COMPUTE_RANK[profile.compute]


# ------------------------------------------------------------------ duplication
def idea_text(idea: Idea) -> frozenset[str]:
    return tokens(" ".join([idea.title, idea.summary, *idea.core_features]))


def product_text(p: ExistingProduct) -> frozenset[str]:
    return tokens(" ".join([p.name, p.summary, *p.core_features]))


def _feature_overlap(idea: Idea, p: ExistingProduct) -> float | None:
    if not p.core_features:
        return None
    pf = [tokens(f) for f in p.core_features]
    hits = sum(1 for f in idea.core_features if any(jaccard(tokens(f), x) >= 0.6 for x in pf))
    return hits / len(idea.core_features)


def _same_user(idea: Idea, p: ExistingProduct) -> bool | None:
    if not p.target_user:
        return None  # unknown: treated conservatively as "same" by the caller
    return jaccard(tokens(idea.target_user), tokens(p.target_user)) >= 0.5


def _novel_tokens(idea: Idea, p: ExistingProduct) -> int:
    base = product_text(p)
    novel: set[str] = set()
    for d in idea.differentiators:
        novel |= tokens(d) - base
    return len(novel)


def duplicate_check(idea: Idea, products: list[ExistingProduct], grounded_in_gap: bool,
                    cfg: DebateConfig) -> DuplicateCheck:
    """Compare an idea with known products.

    duplicate   : near-identical text (>= product_dup_hard), or similar text for the same user,
                  or most features already exist for the same user.
    rescued     : would be a duplicate, but its own features are not copies, a differentiator adds
                  new content AND the idea is tied to a real gap. Reported as a caveat, never
                  silently. Copied features are never excused by a differentiator claim.
    """
    if not products:
        return DuplicateCheck(verdict="no_reference_products")
    it = idea_text(idea)
    best = max(products, key=lambda p: jaccard(it, product_text(p)))
    sim = round(jaccard(it, product_text(best)), 3)
    overlap = _feature_overlap(idea, best)
    same = _same_user(idea, best)
    same_eff = True if same is None else same

    dup = (sim >= cfg.product_dup_hard
           or (same_eff and sim >= cfg.product_dup_same_user)
           or (same_eff and overlap is not None and overlap >= cfg.feature_overlap_dup))
    verdict = "clear"
    if dup:
        features_copied = overlap is not None and overlap >= cfg.feature_overlap_dup
        rescued = (sim < cfg.product_dup_hard and grounded_in_gap and not features_copied
                   and _novel_tokens(idea, best) >= cfg.min_novel_tokens)
        verdict = "rescued_by_differentiation" if rescued else "duplicate"
    return DuplicateCheck(verdict=verdict, closest_product=best.name, similarity=sim,
                          feature_overlap=None if overlap is None else round(overlap, 3),
                          same_user=same)


def candidate_similarity(a: Idea, b: Idea) -> float:
    return round(jaccard(idea_text(a), idea_text(b)), 3)


# ------------------------------------------------------------------ hard issues
def _sys(category: str, text: str, suggestion: str, severity: str = "blocking",
         evidence_ids: list[str] | None = None, **details) -> Objection:
    return Objection(category=category, text=text, suggestion=suggestion, severity=severity,
                     evidence_ids=evidence_ids or [], source="system", supported=True,
                     details=details)


def hard_issues(idea: Idea, profile: StudentProfile, cfg: DebateConfig, *,
                grounding_evidence: list[str], grounding_platforms: int, gap_ids: list[str],
                products: list[ExistingProduct]) -> tuple[list[Objection], HoursReport, DuplicateCheck]:
    """Every rule the code can verify itself. Blocking issues stop an idea being accepted."""
    issues: list[Objection] = []

    # evidence / grounding ------------------------------------------------------
    if not gap_ids:
        issues.append(_sys("evidence", "Idea is not tied to any identified gap.",
                           "Cite a gap id from the research or have the Gap Analyst link one."))
    if len(grounding_evidence) < cfg.min_evidence_per_idea:
        issues.append(_sys(
            "evidence",
            f"Only {len(grounding_evidence)} valid evidence id(s); at least "
            f"{cfg.min_evidence_per_idea} are required.",
            "Cite evidence ids that exist in the research bundle; do not invent them.",
            have=len(grounding_evidence), need=cfg.min_evidence_per_idea))
    elif (len(grounding_evidence) < cfg.warn_below_evidence
          or grounding_platforms < cfg.warn_below_platforms):
        issues.append(_sys(
            "evidence",
            f"Thin evidence: {len(grounding_evidence)} item(s) on {grounding_platforms} platform(s); "
            f"the verdict engine's evidence gate needs {cfg.warn_below_evidence}+ items on "
            f"{cfg.warn_below_platforms}+ platforms.",
            "Collect more independent evidence before validating.", severity="minor"))

    # capacity ------------------------------------------------------------------
    hours = hours_report(idea, profile, cfg)
    if not hours.fits:
        issues.append(_sys(
            "feasibility",
            f"Needs about {hours.effective:g} h but only {hours.usable:g} usable h are available "
            f"({hours.capacity_total:g} h total, {cfg.capacity_margin:.0%} margin): "
            f"over by {hours.shortfall:g} h.",
            "Cut scope, drop features, or extend the timeline/team.",
            effective=hours.effective, usable=hours.usable, shortfall=hours.shortfall,
            ratio=round(hours.effective / hours.usable, 2) if hours.usable else None))

    # resources -----------------------------------------------------------------
    if not compute_ok(idea, profile):
        issues.append(_sys(
            "resources",
            f"Needs '{idea.compute_needed}' compute but the student has '{profile.compute}'.",
            "Use a smaller model or a hosted API that fits the student's compute.",
            needed=idea.compute_needed, available=profile.compute))

    # differentiation / duplication ------------------------------------------
    if not idea.differentiators:
        issues.append(_sys("weak_differentiation", "No differentiator is stated.",
                           "State what existing products do not do, tied to a gap."))
    dup = duplicate_check(idea, products, grounded_in_gap=bool(gap_ids), cfg=cfg)
    if dup.verdict == "duplicate":
        issues.append(_sys(
            "duplication",
            f"Too close to existing product '{dup.closest_product}' "
            f"(similarity {dup.similarity}, feature overlap {dup.feature_overlap}).",
            f"Change the core features or target user, or pick another gap than {dup.closest_product}.",
            similarity=dup.similarity, product=dup.closest_product))
    elif dup.verdict == "rescued_by_differentiation":
        issues.append(_sys(
            "duplication",
            f"Overlaps with '{dup.closest_product}' (similarity {dup.similarity}); accepted only "
            f"because the stated differentiators add new content tied to a gap.",
            "Verify the differentiation in Validate (Competition and Differentiation scorers).",
            severity="minor", similarity=dup.similarity, product=dup.closest_product))
    return issues, hours, dup


def summarise_hours(h: HoursReport) -> str:
    return (f"{h.effective:g} h needed vs {h.usable:g} usable "
            f"({short(', '.join(h.missing_skills) or 'no missing skills', 60)})")
