"""Envato eligibility & AI-content policy gate.

This is the single most important file in the Envato skill: it is the
hard stop the whole `/generate_envato` workflow is built around. Nothing
in config.yaml can override it (`prohibit_ai_generated_download_assets`
in config.yaml is a belt-and-suspenders *acknowledgement* of this file's
rule, not a switch that controls it).

Sourced from Envato's official Author help center:
  https://help.author.envato.com/hc/en-us/articles/53981083605913-Author-applications-are-paused
  https://help.author.envato.com/hc/en-us/articles/13313674070681-AI-generated-content-policy-for-Market-and-Elements/

Last verified: 2026-12-11, via Envato Help Center search snippets (the
help.author.envato.com host was not directly reachable from this build
environment's network policy — re-fetch both URLs directly before
relying on this file in production, and update AS_OF/SOURCE_NOTES).

Findings as of last verification:
 1. New Envato author applications/sign-ups are paused. Reopening has
    been announced and pushed back multiple times with conflicting
    dates; at least one official revision explicitly listed
    "Stock Photography" as NOT included in the categories under
    consideration for reopening. Treat author status as "not eligible"
    unless the user supplies evidence of an approved, existing author
    account in a category that is currently open.
 2. Envato's AI-generated content policy prohibits selling AI-generated
    work as a standalone item OR as the primary component of an item's
    downloadable file, across Market and Elements, for every content
    type. AI-generated content is allowed ONLY in item *previews*, never
    in the actual download.

Because stock photography IS the downloadable file (there is no
separate "preview vs download" split the way there is for, say, a
website template whose live demo is a preview of code), an AI-generated
image can never legally be the Envato *product* here. It can only ever
be an internal/preview asset. This module enforces exactly that.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

AS_OF = "2026-12-11"
SOURCE_URLS = (
    "https://help.author.envato.com/hc/en-us/articles/53981083605913-Author-applications-are-paused",
    "https://help.author.envato.com/hc/en-us/articles/13313674070681-AI-generated-content-policy-for-Market-and-Elements/",
)

AUTHOR_APPLICATIONS_PAUSED = True
STOCK_PHOTOGRAPHY_EXCLUDED_FROM_REOPENING = True
AI_CONTENT_ALLOWED_AS_DOWNLOAD = False
AI_CONTENT_ALLOWED_AS_PREVIEW_ONLY = True


class AssetRole(str, Enum):
    AI_PREVIEW = "ai_preview"                 # internal concept/preview only, never shipped as the download
    ORIGINAL_DOWNLOADABLE = "original_downloadable"  # human-created, user-supplied, rights verified
    RESEARCH_REFERENCE = "research_reference"         # never submitted anywhere


@dataclass
class AuthorAccountStatus:
    is_existing_approved_author: bool
    approved_categories: list[str] = field(default_factory=list)
    category_currently_open_for_submissions: bool = False
    evidence_notes: str = ""


@dataclass
class AssetSubmissionInput:
    role: AssetRole
    category: str
    is_ai_generated: bool
    provenance_verified: bool          # True only if ownership/human-authorship was actually checked
    has_commercial_rights: bool
    has_model_release: bool | None     # None = not applicable
    has_property_release: bool | None  # None = not applicable
    technical_requirements_met: bool
    author_status: AuthorAccountStatus


@dataclass
class EligibilityResult:
    eligible_for_submission: bool
    blocking_reasons: list[str] = field(default_factory=list)
    allowed_use: str = ""  # e.g. "internal preview only", "not permitted", "eligible for submission"


def check_eligibility(sub: AssetSubmissionInput) -> EligibilityResult:
    reasons: list[str] = []

    # Gate 1: author account
    if not sub.author_status.is_existing_approved_author:
        reasons.append(
            "No existing approved Envato author account on file. New author "
            "applications are currently paused "
            f"(as of {AS_OF}) — see {SOURCE_URLS[0]}. The pipeline cannot "
            "create or imply an author account."
        )
    if sub.category not in sub.author_status.approved_categories:
        reasons.append(
            f"Author account is not approved for category '{sub.category}'."
        )
    if not sub.author_status.category_currently_open_for_submissions:
        reasons.append(
            f"Category '{sub.category}' is not currently open for new "
            "submissions on this author's account."
        )
    if sub.category.lower() in ("stock photography", "photos") and STOCK_PHOTOGRAPHY_EXCLUDED_FROM_REOPENING:
        reasons.append(
            "Stock Photography has been explicitly excluded from Envato's "
            "author-reopening plans in the most recently verified policy "
            f"revision (as of {AS_OF}) — see {SOURCE_URLS[0]}."
        )

    # Gate 2: AI content policy — this is the hard, non-overridable rule
    if sub.is_ai_generated:
        if sub.role == AssetRole.ORIGINAL_DOWNLOADABLE:
            reasons.append(
                "AI-generated content cannot be submitted as a downloadable "
                "item or as the primary component of one, under any "
                f"category, per Envato policy (as of {AS_OF}) — see "
                f"{SOURCE_URLS[1]}. This asset must stay AI_PREVIEW or be "
                "excluded from submission entirely."
            )
        elif sub.role == AssetRole.AI_PREVIEW and not AI_CONTENT_ALLOWED_AS_PREVIEW_ONLY:
            reasons.append("AI preview assets are not currently permitted either.")
        # AI_PREVIEW role with the module flag True: no blocking reason here,
        # but it is still never "submitted" as a product — see allowed_use below.

    # Gate 3: original downloadable provenance, if that's the role being checked
    if sub.role == AssetRole.ORIGINAL_DOWNLOADABLE and not sub.is_ai_generated:
        if not sub.provenance_verified:
            reasons.append("Original asset's ownership/human-authorship has not been verified.")
        if not sub.has_commercial_rights:
            reasons.append("Commercial rights for this original asset are not confirmed.")
        if sub.has_model_release is False:
            reasons.append("Asset requires a model release that is not on file.")
        if sub.has_property_release is False:
            reasons.append("Asset requires a property release that is not on file.")
        if not sub.technical_requirements_met:
            reasons.append("Asset does not meet current Envato technical requirements.")

    eligible = not reasons

    if sub.is_ai_generated and sub.role == AssetRole.AI_PREVIEW:
        allowed_use = "internal preview / market-research reference only — never submitted as a product"
    elif eligible:
        allowed_use = "eligible for submission via the authorized Envato author workflow"
    else:
        allowed_use = "not permitted"

    return EligibilityResult(
        eligible_for_submission=eligible and sub.role == AssetRole.ORIGINAL_DOWNLOADABLE,
        blocking_reasons=reasons,
        allowed_use=allowed_use,
    )
