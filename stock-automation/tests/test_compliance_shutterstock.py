import pytest

from core.compliance.shutterstock_rules import (
    AssetRole,
    ShutterstockSubmissionInput,
    check_submission,
    normalize_category,
)
from providers.marketplace.shutterstock import ShutterstockNotEligibleError, gate_or_raise


def _base_valid(**overrides) -> ShutterstockSubmissionInput:
    defaults = dict(
        role=AssetRole.ORIGINAL_SUBMISSION,
        description="Remote worker typing on a laptop at a sunlit wooden desk in a modern apartment.",
        keywords=[
            "remote work", "home office", "laptop", "desk", "productivity",
            "freelancer", "natural light", "workspace",
        ],
        categories=["Business/Finance", "Interiors"],
        is_ai_generated=False,
        provenance_verified=True,
        has_commercial_rights=True,
        depicts_identifiable_person=False,
        has_model_release=False,
        depicts_recognizable_property=False,
        has_property_release=False,
        is_editorial=False,
        is_illustration=False,
        is_mature_content=False,
        technical={"megapixels": 6.0, "file_size_mb": 3.5, "format": "JPEG", "color_profile": "sRGB"},
    )
    defaults.update(overrides)
    return ShutterstockSubmissionInput(**defaults)


def test_valid_original_submission_passes():
    result = check_submission(_base_valid())
    assert result.passed is True
    assert result.eligible_for_submission is True
    assert result.blocking_reasons == []


def test_ai_generated_as_original_submission_is_always_blocked():
    result = check_submission(_base_valid(is_ai_generated=True))
    assert result.passed is False
    assert result.eligible_for_submission is False
    assert any("prohibits contributors from submitting third-party AI-generated" in r for r in result.blocking_reasons)


def test_ai_preview_role_never_marked_eligible_for_submission():
    result = check_submission(_base_valid(role=AssetRole.AI_PREVIEW, is_ai_generated=True))
    assert result.eligible_for_submission is False
    assert "preview" in result.allowed_use


def test_gate_or_raise_blocks_ai_submission():
    with pytest.raises(ShutterstockNotEligibleError):
        gate_or_raise(_base_valid(is_ai_generated=True))


def test_missing_provenance_blocks_submission():
    result = check_submission(_base_valid(provenance_verified=False))
    assert result.eligible_for_submission is False
    assert any("copyright ownership" in r for r in result.blocking_reasons)


def test_identifiable_person_without_model_release_blocks_commercial():
    result = check_submission(_base_valid(depicts_identifiable_person=True, has_model_release=False))
    assert result.eligible_for_submission is False
    assert any("model release" in r for r in result.blocking_reasons)


def test_identifiable_person_allowed_for_editorial_without_release():
    result = check_submission(
        _base_valid(
            depicts_identifiable_person=True,
            has_model_release=False,
            is_editorial=True,
            has_commercial_rights=False,
        )
    )
    assert result.eligible_for_submission is True
    assert result.required_flags["editorial"] is True


def test_recognizable_property_without_release_blocks_commercial():
    result = check_submission(_base_valid(depicts_recognizable_property=True, has_property_release=False))
    assert result.eligible_for_submission is False
    assert any("property release" in r for r in result.blocking_reasons)


def test_keywords_below_shutterstock_min_7_blocked():
    result = check_submission(_base_valid(keywords=["a", "b", "c", "d", "e", "f"]))
    assert result.eligible_for_submission is False
    assert any("7-50" in r for r in result.blocking_reasons)


def test_invalid_category_blocked():
    result = check_submission(_base_valid(categories=["Made Up Category"]))
    assert result.eligible_for_submission is False
    assert any("not an official Shutterstock category" in r for r in result.blocking_reasons)


def test_more_than_two_categories_blocked():
    result = check_submission(_base_valid(categories=["People", "Business/Finance", "Interiors"]))
    assert result.eligible_for_submission is False
    assert any("1-2" in r for r in result.blocking_reasons)


def test_description_too_long_or_ai_phrase_blocked():
    long_desc = "a" * 201
    res_long = check_submission(_base_valid(description=long_desc))
    assert res_long.eligible_for_submission is False

    res_ai = check_submission(_base_valid(description="Modern office desk created with Midjourney style"))
    assert res_ai.eligible_for_submission is False
    assert any("midjourney" in r for r in res_ai.blocking_reasons)


def test_technical_limits_enforced():
    res_mp = check_submission(
        _base_valid(technical={"megapixels": 3.2, "file_size_mb": 2.0, "format": "JPEG", "color_profile": "sRGB"})
    )
    assert res_mp.eligible_for_submission is False

    res_mb = check_submission(
        _base_valid(technical={"megapixels": 12.0, "file_size_mb": 55.0, "format": "JPEG", "color_profile": "sRGB"})
    )
    assert res_mb.eligible_for_submission is False

    res_fmt = check_submission(
        _base_valid(technical={"megapixels": 12.0, "file_size_mb": 5.0, "format": "PNG", "color_profile": "sRGB"})
    )
    assert res_fmt.eligible_for_submission is False


def test_normalize_category_case_insensitive():
    assert normalize_category("business/finance") == "Business/Finance"
    assert normalize_category("not real") is None
