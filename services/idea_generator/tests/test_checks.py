from src.checks import (
    candidate_similarity,
    compute_ok,
    duplicate_check,
    hard_issues,
    hours_report,
    split_valid_ids,
)
from src.config import DebateConfig
from src.models import ExistingProduct

from .helpers import idea, profile

CFG = DebateConfig()


def test_split_valid_ids_exact_match_and_dedupe():
    valid, invalid = split_valid_ids(["a#c0", "b#c0", "a#c0", "A#c0", "zzz"], {"a#c0", "b#c0"})
    assert valid == ["a#c0", "b#c0"] and invalid == ["A#c0", "zzz"]


def test_hours_fit_with_margin():
    h = hours_report(idea(), profile(), CFG)  # 56 h vs 80 usable
    assert h.fits and h.usable == 80 and h.shortfall == 0


def test_hours_violation_reports_shortfall():
    h = hours_report(idea(estimated_hours=200, core_features=["a", "b", "c"]), profile(), CFG)
    assert not h.fits and h.shortfall == 120


def test_optimistic_estimate_is_floored_by_heuristic():
    # agent claims 5 h for 6 features; heuristic floor is 20 + 6*12 = 92 h > 80 usable
    big = idea(estimated_hours=5, core_features=list("abcdef"), required_skills=[])
    h = hours_report(big, profile(), CFG)
    assert h.effective == 92 and not h.fits


def test_missing_skills_add_learning_time():
    i = idea(required_skills=["python", "rust"], core_features=["a", "b", "c"], estimated_hours=1)
    h = hours_report(i, profile(), CFG)
    assert h.missing_skills == ["rust"] and h.heuristic_floor == 20 + 36 + 15


def test_team_size_and_goal_hours_scale_capacity():
    solo = hours_report(idea(estimated_hours=150, core_features=["a"]), profile(hours_per_week=2), CFG)
    team = hours_report(idea(estimated_hours=150, core_features=["a"]), profile(hours_per_week=10, team_size=3), CFG)
    assert not solo.fits and team.fits


def test_compute_ladder():
    assert compute_ok(idea(compute_needed="laptop"), profile(compute="laptop"))
    assert not compute_ok(idea(compute_needed="paid"), profile(compute="free_gpu"))
    assert compute_ok(idea(compute_needed="free_gpu"), profile(compute="paid"))


PRODUCT = ExistingProduct(name="SlideTrack", summary="Track which lecture slides were reviewed",
                          core_features=["slide checklist", "review reminders", "progress chart"],
                          target_user="university students")


def test_renamed_copy_is_duplicate():
    copy = idea(title="SlideTrack Pro", differentiators=["nicer colours"])
    d = duplicate_check(copy, [PRODUCT], grounded_in_gap=True, cfg=CFG)
    assert d.verdict == "duplicate" and d.closest_product == "SlideTrack"


def test_differentiated_idea_is_clear():
    other = idea(title="Voice quiz generator", summary="Quiz yourself aloud on podcast transcripts",
                 core_features=["speech recognition", "question bank"], target_user="language learners")
    assert duplicate_check(other, [PRODUCT], True, CFG).verdict == "clear"


def test_differentiation_can_rescue_moderate_overlap_but_not_without_gap():
    mid = idea(title="Lecture review tracker", summary="Track lecture slides reviewed with offline sync",
               core_features=["slide checklist", "offline sync", "group sessions"],
               differentiators=["offline first sync across devices with conflict merging"])
    d = duplicate_check(mid, [PRODUCT], True, CFG)
    assert d.verdict in ("clear", "rescued_by_differentiation")
    # force a duplicate verdict then show the gap requirement
    cfg = DebateConfig(product_dup_same_user=0.1)
    assert duplicate_check(mid, [PRODUCT], True, cfg).verdict == "rescued_by_differentiation"
    assert duplicate_check(mid, [PRODUCT], False, cfg).verdict == "duplicate"


def test_near_identical_never_rescued():
    twin = idea(differentiators=["completely novel interdimensional synergy engine"])
    assert duplicate_check(twin, [PRODUCT], True, CFG).verdict == "duplicate"


def test_no_products_means_no_reference():
    assert duplicate_check(idea(), [], True, CFG).verdict == "no_reference_products"


def test_candidate_similarity_identical_is_one():
    assert candidate_similarity(idea("a"), idea("b")) == 1.0


def _issues(i, **kw):
    args = {"grounding_evidence": ["e1#c0", "e2#c0", "e3#c0"], "grounding_platforms": 3,
                "gap_ids": ["g1"], "products": []}
    args.update(kw)
    return hard_issues(i, profile(), CFG, **args)[0]


def test_clean_idea_has_no_issues():
    assert _issues(idea()) == []


def test_missing_evidence_and_gap_are_blocking():
    cats = [(o.category, o.severity) for o in _issues(idea(), grounding_evidence=[], gap_ids=[])]
    assert cats.count(("evidence", "blocking")) == 2


def test_thin_evidence_is_only_a_warning():
    issues = _issues(idea(), grounding_evidence=["e1#c0", "e2#c0"], grounding_platforms=1)
    assert [o.severity for o in issues] == ["minor"]


def test_no_differentiator_blocking():
    assert any(o.category == "weak_differentiation" for o in _issues(idea(differentiators=[])))


def test_hours_and_compute_blocking():
    issues = _issues(idea(estimated_hours=500, compute_needed="paid"))
    assert {"feasibility", "resources"} <= {o.category for o in issues if o.severity == "blocking"}
    assert all(o.source == "system" and o.supported for o in issues)
