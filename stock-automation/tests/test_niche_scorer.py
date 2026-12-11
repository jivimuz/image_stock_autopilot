import pytest

from core.niche_research.scorer import NicheCandidate, rank_candidates, select_top_niche


def make_candidate(name, **scores):
    base = {"demand": 50, "competition_opportunity": 50, "commercial_usefulness": 50,
            "visual_differentiation": 50, "production_feasibility": 50}
    base.update(scores)
    return NicheCandidate(name=name, category="Test", scores=base)


def test_weighted_score_matches_spec_weights():
    c = make_candidate("A", demand=100, competition_opportunity=0, commercial_usefulness=0,
                        visual_differentiation=0, production_feasibility=0)
    c.validate()
    assert c.weighted_score == 30.0  # only demand (30%) contributes


def test_rank_candidates_orders_by_weighted_score_desc():
    strong = make_candidate("Strong", demand=90, commercial_usefulness=90)
    weak = make_candidate("Weak", demand=10, commercial_usefulness=10)
    ranked = rank_candidates([weak, strong])
    assert ranked[0]["name"] == "Strong"
    assert ranked[0]["rank"] == 1


def test_validate_rejects_out_of_range_score():
    c = NicheCandidate(name="Bad", category="Test", scores={
        "demand": 150, "competition_opportunity": 50, "commercial_usefulness": 50,
        "visual_differentiation": 50, "production_feasibility": 50})
    with pytest.raises(ValueError):
        c.validate()


def test_validate_rejects_missing_field():
    c = NicheCandidate(name="Bad", category="Test", scores={"demand": 50})
    with pytest.raises(ValueError):
        c.validate()


def test_select_top_niche_skips_excluded():
    strong = make_candidate("Strong", demand=90)
    weak = make_candidate("Weak", demand=10)
    picked = select_top_niche([strong, weak], exclude={"Strong"})
    assert picked["name"] == "Weak"


def test_select_top_niche_raises_when_all_excluded():
    strong = make_candidate("Strong", demand=90)
    with pytest.raises(RuntimeError):
        select_top_niche([strong], exclude={"Strong"})
