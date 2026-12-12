"""Shutterstock contributor compliance & AI-content policy rules.

Sourced from Shutterstock's official contributor documentation. Re-verify
periodically — marketplaces update these policies — by re-reading:
  https://support.submit.shutterstock.com/s/article/Does-Shutterstock-accept-AI-generated-content
  https://support.submit.shutterstock.com/s/article/Technical-Requirements-for-Images
  https://support.submit.shutterstock.com/s/article/How-do-I-upload-metadata-using-a-CSV-file
  https://submit.shutterstock.com/legal/terms

Last verified: 2026-12-12.

Key rules this module enforces before any upload is attempted:
 - Third-party / external AI-generated content is PROHIBITED for
   contributor submission on Shutterstock (Contributor Terms Sections
   13d and 13f require legal copyright ownership). Submitting AI-generated
   images created with external generators (Midjourney, DALL-E, Stable
   Diffusion, Imagen, Firefly, Flux, etc.) leads to rejection and risks
   account suspension/termination.
 - AI-generated images in this pipeline may ONLY be classified as
   `ai_preview` (internal creative-direction / shot-list concept
   reference) and are NEVER eligible for upload to Shutterstock.
 - Eligible submissions must be original, human-created assets
   (`role=original_submission`, `is_ai_generated=False`) with verified
   ownership/provenance and commercial rights.
 - Commercial submissions depicting an identifiable person require a
   signed model release (unless submitted as Editorial).
 - Commercial submissions depicting recognizable private property or
   trademarked buildings/artworks require a signed property release
   (unless submitted as Editorial).
 - Description (title): 5–200 characters, natural descriptive sentence,
   no AI-generator phrases, no keyword stuffing.
 - Keywords: 7–50 keywords, no duplicates, no AI-generator phrases.
 - Categories: 1 or 2 official Shutterstock categories.
 - Technical limits: JPEG (or TIFF), sRGB color profile, >=4.0 MP
   (<=100.0 MP), <=50.0 MB for web browser upload.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

AS_OF = "2026-12-12"

MIN_MEGAPIXELS = 4.0
MAX_MEGAPIXELS = 100.0
MAX_FILE_SIZE_MB = 50.0
ALLOWED_FORMATS = ("JPEG", "TIFF")
REQUIRED_COLOR_PROFILE = "sRGB"
MIN_KEYWORDS = 7
MAX_KEYWORDS = 50
MIN_DESCRIPTION_CHARS = 5
MAX_DESCRIPTION_CHARS = 200
MAX_CATEGORIES = 2

EXTERNAL_AI_SUBMISSIONS_ALLOWED = False

FORBIDDEN_TEXT_PHRASES = (
    "generative ai",
    "ai generated",
    "ai-generated",
    "midjourney",
    "dall-e",
    "dall·e",
    "stable diffusion",
    "firefly",
    "imagen",
    "flux",
)

SHUTTERSTOCK_CATEGORIES = (
    "Abstract",
    "Animals/Wildlife",
    "Arts",
    "Backgrounds/Textures",
    "Beauty/Fashion",
    "Buildings/Landmarks",
    "Business/Finance",
    "Celebrities",
    "Education",
    "Food and Drink",
    "Healthcare/Medical",
    "Holidays",
    "Industrial",
    "Interiors",
    "Miscellaneous",
    "Nature",
    "Objects",
    "Parks/Outdoor",
    "People",
    "Religion",
    "Science",
    "Signs/Symbols",
    "Sports/Recreation",
    "Technology",
    "Transportation",
    "Vintage",
)

_CATEGORIES_LOWER = {c.lower(): c for c in SHUTTERSTOCK_CATEGORIES}

SOURCE_URLS = (
    "https://support.submit.shutterstock.com/s/article/Does-Shutterstock-accept-AI-generated-content",
    "https://support.submit.shutterstock.com/s/article/Technical-Requirements-for-Images",
    "https://support.submit.shutterstock.com/s/article/How-do-I-upload-metadata-using-a-CSV-file",
    "https://submit.shutterstock.com/legal/terms",
)


class AssetRole(str, Enum):
    AI_PREVIEW = "ai_preview"                  # internal shot-list / concept preview only; never uploaded
    ORIGINAL_SUBMISSION = "original_submission"  # human-created, user-supplied, copyright verified
    RESEARCH_REFERENCE = "research_reference"    # never submitted anywhere


@dataclass
class ShutterstockSubmissionInput:
    role: AssetRole
    description: str
    keywords: list[str]
    categories: list[str]
    is_ai_generated: bool
    provenance_verified: bool          # True only if human authorship/copyright was verified
    has_commercial_rights: bool
    depicts_identifiable_person: bool
    has_model_release: bool
    depicts_recognizable_property: bool
    has_property_release: bool
    is_editorial: bool = False
    is_illustration: bool = False
    is_mature_content: bool = False
    technical: dict = field(default_factory=dict)  # from core.image_processing.processor.ProcessedImage.__dict__


@dataclass
class ShutterstockComplianceResult:
    passed: bool
    eligible_for_submission: bool
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    allowed_use: str = ""
    required_flags: dict[str, bool] = field(default_factory=dict)


def normalize_category(category: str) -> str | None:
    """Return the canonical Shutterstock category name, or None if invalid."""
    return _CATEGORIES_LOWER.get(category.strip().lower())


def check_submission(sub: ShutterstockSubmissionInput) -> ShutterstockComplianceResult:
    reasons: list[str] = []
    warnings: list[str] = []

    # --- Gate 1: Hard, non-overridable AI content policy ---
    if sub.is_ai_generated:
        if sub.role == AssetRole.ORIGINAL_SUBMISSION:
            reasons.append(
                "Shutterstock prohibits contributors from submitting third-party "
                f"AI-generated content (as of {AS_OF}) — see {SOURCE_URLS[0]}. "
                "Contributor Terms require provable copyright ownership. "
                "Keep AI images as role='ai_preview' for internal concepting only, "
                "or submit to a marketplace that permits disclosed AI (e.g. Adobe Stock)."
            )
        elif sub.role == AssetRole.AI_PREVIEW:
            # Preview-only is allowed locally, never eligible for upload
            return ShutterstockComplianceResult(
                passed=True,
                eligible_for_submission=False,
                blocking_reasons=[],
                warnings=[],
                allowed_use="internal concept / shot-list preview only — never uploaded to Shutterstock",
                required_flags={},
            )
        else:
            return ShutterstockComplianceResult(
                passed=True,
                eligible_for_submission=False,
                blocking_reasons=[],
                warnings=[],
                allowed_use="research reference only — never uploaded to Shutterstock",
                required_flags={},
            )

    if sub.role != AssetRole.ORIGINAL_SUBMISSION:
        return ShutterstockComplianceResult(
            passed=True,
            eligible_for_submission=False,
            blocking_reasons=[],
            warnings=[],
            allowed_use=f"non-submission role ({sub.role.value}) — never uploaded to Shutterstock",
            required_flags={},
        )

    # --- Gate 2: Provenance & copyright ownership ---
    if not sub.provenance_verified:
        reasons.append(
            "Original human authorship / copyright ownership has not been verified. "
            "Shutterstock Contributor Terms require contributors to own full copyright."
        )
    if not sub.has_commercial_rights and not sub.is_editorial:
        reasons.append(
            "Commercial rights for this asset have not been confirmed (required "
            "for non-editorial Shutterstock submissions)."
        )

    # --- Gate 3: Releases ---
    if sub.depicts_identifiable_person and not sub.has_model_release and not sub.is_editorial:
        reasons.append(
            "Image depicts an identifiable person with no model release on file. "
            "Shutterstock requires a signed model release for commercial use "
            "(or mark as Editorial if genuinely newsworthy/editorial)."
        )
    if sub.depicts_recognizable_property and not sub.has_property_release and not sub.is_editorial:
        reasons.append(
            "Image depicts recognizable private property or trademarked subject "
            "with no property release on file. Shutterstock requires a signed "
            "property release for commercial use (or mark as Editorial if applicable)."
        )

    # --- Gate 4: Description (title) ---
    desc = sub.description.strip()
    if len(desc) < MIN_DESCRIPTION_CHARS:
        reasons.append(
            f"Description is too short ({len(desc)} chars; minimum {MIN_DESCRIPTION_CHARS})."
        )
    if len(desc) > MAX_DESCRIPTION_CHARS:
        reasons.append(
            f"Description exceeds Shutterstock's {MAX_DESCRIPTION_CHARS}-character limit ({len(desc)} chars)."
        )
    desc_lower = desc.lower()
    for phrase in FORBIDDEN_TEXT_PHRASES:
        if phrase in desc_lower:
            reasons.append(f"Description contains forbidden AI-generator phrase '{phrase}'.")

    # --- Gate 5: Keywords (7-50) ---
    kw_clean = [k.strip() for k in sub.keywords if k.strip()]
    kw_lower = [k.lower() for k in kw_clean]
    if not (MIN_KEYWORDS <= len(kw_clean) <= MAX_KEYWORDS):
        reasons.append(
            f"Keyword count {len(kw_clean)} outside Shutterstock's "
            f"{MIN_KEYWORDS}-{MAX_KEYWORDS} range."
        )
    if len(kw_clean) != len(set(kw_lower)):
        warnings.append("Duplicate keywords detected (keyword stuffing risk).")
    for phrase in FORBIDDEN_TEXT_PHRASES:
        if any(phrase in k for k in kw_lower):
            reasons.append(f"Keywords contain forbidden AI-generator phrase '{phrase}'.")

    # --- Gate 6: Categories (1 or 2 official categories) ---
    if not (1 <= len(sub.categories) <= MAX_CATEGORIES):
        reasons.append(
            f"Category count {len(sub.categories)} outside Shutterstock's 1-{MAX_CATEGORIES} range."
        )
    for cat in sub.categories:
        if normalize_category(cat) is None:
            reasons.append(
                f"Category '{cat}' is not an official Shutterstock category. "
                f"Allowed: {', '.join(SHUTTERSTOCK_CATEGORIES)}."
            )

    # --- Gate 7: Technical requirements ---
    tech = sub.technical or {}
    mp = tech.get("megapixels", 0)
    size_mb = tech.get("file_size_mb", 0)
    fmt = tech.get("format", "")
    profile = tech.get("color_profile", "")

    if not (MIN_MEGAPIXELS <= mp <= MAX_MEGAPIXELS):
        reasons.append(
            f"Resolution {mp}MP outside Shutterstock's {MIN_MEGAPIXELS}-{MAX_MEGAPIXELS}MP range."
        )
    if size_mb <= 0 or size_mb > MAX_FILE_SIZE_MB:
        reasons.append(
            f"File size {size_mb}MB outside Shutterstock's (0, {MAX_FILE_SIZE_MB}]MB web upload limit."
        )
    if fmt not in ALLOWED_FORMATS:
        reasons.append(f"Format '{fmt}' is not one of Shutterstock's accepted formats {ALLOWED_FORMATS}.")
    if profile != REQUIRED_COLOR_PROFILE:
        reasons.append(f"Color profile '{profile}' is not {REQUIRED_COLOR_PROFILE}.")

    passed = not reasons
    required_flags = {
        "editorial": sub.is_editorial,
        "illustration": sub.is_illustration,
        "mature_content": sub.is_mature_content,
    }
    allowed_use = (
        "eligible for submission via Shutterstock Contributor Portal"
        if passed
        else "not permitted — resolve blocking_reasons before upload"
    )
    return ShutterstockComplianceResult(
        passed=passed,
        eligible_for_submission=passed,
        blocking_reasons=reasons,
        warnings=warnings,
        allowed_use=allowed_use,
        required_flags=required_flags,
    )
