import pytest

from core.niche_research.scorer import (
    NicheCandidate,
    check_marketplace_niche_rules,
    rank_candidates,
    select_top_niche,
)


def make_candidate(name, asset_type=None, **scores):
    base = {"demand": 50, "competition_opportunity": 50, "commercial_usefulness": 50,
            "visual_differentiation": 50, "production_feasibility": 50}
    base.update(scores)
    return NicheCandidate(name=name, category="Test", scores=base, asset_type=asset_type)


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


def test_adobe_and_shutterstock_rules_require_high_demand_low_competition():
    good_ai = make_candidate("High Demand AI", asset_type="ai_image", demand=85, competition_opportunity=78)
    good_vec = make_candidate("High Demand Vector", asset_type="vector", demand=80, competition_opportunity=75)
    saturated = make_candidate("Saturated", asset_type="ai_image", demand=95, competition_opportunity=30)

    assert check_marketplace_niche_rules(good_ai, "adobe") == []
    assert check_marketplace_niche_rules(good_vec, "shutterstock") == []
    assert any("competition_opportunity" in v for v in check_marketplace_niche_rules(saturated, "adobe"))

    picked = select_top_niche([saturated, good_vec], marketplace="adobe", enforce_rules=True)
    assert picked["name"] == "High Demand Vector"


def test_envato_rules_require_vector_only():
    ai_candidate = make_candidate("AI Photo", asset_type="ai_image", demand=95, competition_opportunity=90)
    missing_type = make_candidate("No Type", asset_type=None, demand=90, competition_opportunity=85)
    vector_candidate = make_candidate("Isometric SaaS Vector Pack", asset_type="vector", demand=82, competition_opportunity=74)

    assert any("not allowed for envato" in v for v in check_marketplace_niche_rules(ai_candidate, "envato"))
    assert any("requires 'asset_type'" in v for v in check_marketplace_niche_rules(missing_type, "envato"))
    assert check_marketplace_niche_rules(vector_candidate, "envato") == []

    picked = select_top_niche(
        [ai_candidate, missing_type, vector_candidate], marketplace="envato", enforce_rules=True
    )
    assert picked["name"] == "Isometric SaaS Vector Pack"
