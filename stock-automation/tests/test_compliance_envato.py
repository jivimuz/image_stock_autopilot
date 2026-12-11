from core.compliance.envato_rules import (
    AssetRole,
    AssetSubmissionInput,
    AuthorAccountStatus,
    check_eligibility,
)

APPROVED_AUTHOR = AuthorAccountStatus(
    is_existing_approved_author=True, approved_categories=["Graphic Templates"],
    category_currently_open_for_submissions=True,
)
NO_AUTHOR = AuthorAccountStatus(is_existing_approved_author=False)


def test_ai_generated_as_downloadable_is_always_blocked():
    sub = AssetSubmissionInput(
        role=AssetRole.ORIGINAL_DOWNLOADABLE, category="Graphic Templates", is_ai_generated=True,
        provenance_verified=True, has_commercial_rights=True, has_model_release=None,
        has_property_release=None, technical_requirements_met=True, author_status=APPROVED_AUTHOR,
    )
    result = check_eligibility(sub)
    assert result.eligible_for_submission is False
    assert any("cannot be submitted as a downloadable item" in r for r in result.blocking_reasons)


def test_ai_preview_role_never_marked_eligible_for_submission():
    sub = AssetSubmissionInput(
        role=AssetRole.AI_PREVIEW, category="Graphic Templates", is_ai_generated=True,
        provenance_verified=True, has_commercial_rights=True, has_model_release=None,
        has_property_release=None, technical_requirements_met=True, author_status=APPROVED_AUTHOR,
    )
    result = check_eligibility(sub)
    assert result.eligible_for_submission is False
    assert "preview" in result.allowed_use


def test_no_author_account_blocks_even_original_content():
    sub = AssetSubmissionInput(
        role=AssetRole.ORIGINAL_DOWNLOADABLE, category="Graphic Templates", is_ai_generated=False,
        provenance_verified=True, has_commercial_rights=True, has_model_release=None,
        has_property_release=None, technical_requirements_met=True, author_status=NO_AUTHOR,
    )
    result = check_eligibility(sub)
    assert result.eligible_for_submission is False
    assert any("author applications are currently paused" in r for r in result.blocking_reasons)


def test_stock_photography_category_always_blocked():
    sub = AssetSubmissionInput(
        role=AssetRole.ORIGINAL_DOWNLOADABLE, category="Stock Photography", is_ai_generated=False,
        provenance_verified=True, has_commercial_rights=True, has_model_release=None,
        has_property_release=None, technical_requirements_met=True,
        author_status=AuthorAccountStatus(
            is_existing_approved_author=True, approved_categories=["Stock Photography"],
            category_currently_open_for_submissions=True,
        ),
    )
    result = check_eligibility(sub)
    assert result.eligible_for_submission is False
    assert any("excluded from Envato's author-reopening plans" in r for r in result.blocking_reasons)


def test_genuinely_eligible_original_asset_passes():
    sub = AssetSubmissionInput(
        role=AssetRole.ORIGINAL_DOWNLOADABLE, category="Graphic Templates", is_ai_generated=False,
        provenance_verified=True, has_commercial_rights=True, has_model_release=None,
        has_property_release=None, technical_requirements_met=True, author_status=APPROVED_AUTHOR,
    )
    result = check_eligibility(sub)
    assert result.eligible_for_submission is True
    assert result.blocking_reasons == []


def test_missing_provenance_blocks_original_asset():
    sub = AssetSubmissionInput(
        role=AssetRole.ORIGINAL_DOWNLOADABLE, category="Graphic Templates", is_ai_generated=False,
        provenance_verified=False, has_commercial_rights=True, has_model_release=None,
        has_property_release=None, technical_requirements_met=True, author_status=APPROVED_AUTHOR,
    )
    result = check_eligibility(sub)
    assert result.eligible_for_submission is False
    assert any("ownership/human-authorship" in r for r in result.blocking_reasons)
