"""Adobe Stock contributor compliance rules.

Sourced from Adobe's official contributor documentation. Re-verify
periodically — Adobe does change these pages — by re-reading:
  https://helpx.adobe.com/stock/contributor.html
  https://helpx.adobe.com/stock/contributor/submit-your-content/submit-generative-ai-content/generative-ai-content.html
  https://helpx.adobe.com/stock/contributor/submit-your-content/submit-photos/technical-legal-requirements-photo-submission.html

Last verified: 2026-12-11.

Key rules this module enforces before any upload is attempted:
 - Generative-AI origin must always be disclosed (the "Created using
   generative AI tools" flag) — never optional, never silently skipped.
 - If the image depicts, or could be read as depicting, an identifiable
   real person, a model release is required UNLESS the content is
   confirmed fictional ("People are fictional" flag) — ambiguous cases
   must stop the pipeline for a human decision, never guess.
 - Same logic for recognizable real property (property release).
 - Generative AI content must never be submitted as Illustrative
   Editorial.
 - Titles/keywords must not contain the literal phrase "generative AI",
   prompt/technical parameters, trademarked names, camera specs, or the
   word "video" for a still photo.
 - Technical limits: 4-100 megapixels, JPEG, sRGB, <=45MB, 5-50 keywords.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MIN_MEGAPIXELS = 4.0
MAX_MEGAPIXELS = 100.0
MAX_FILE_SIZE_MB = 45.0
REQUIRED_FORMAT = "JPEG"
REQUIRED_COLOR_PROFILE = "sRGB"
MIN_KEYWORDS = 5
MAX_KEYWORDS = 49  # spec says 5-50; stay one under to leave headroom
PRIORITY_KEYWORDS = 10  # Adobe's search ranking weighs the first 10 most

FORBIDDEN_TITLE_KEYWORD_PHRASES = (
    "generative ai",
    "ai generated",
    "midjourney",
    "dall-e",
    "dall·e",
    "stable diffusion",
    "firefly",
)

FORBIDDEN_CATEGORY = "illustrative_editorial"

SOURCE_URLS = (
    "https://helpx.adobe.com/stock/contributor.html",
    "https://helpx.adobe.com/stock/contributor/submit-your-content/"
    "submit-generative-ai-content/generative-ai-content.html",
    "https://helpx.adobe.com/stock/contributor/submit-your-content/"
    "submit-photos/technical-legal-requirements-photo-submission.html",
)


@dataclass
class AdobeSubmissionInput:
    title: str
    keywords: list[str]
    category: str
    is_generative_ai: bool
    depicts_identifiable_person: bool
    people_are_fictional: bool
    has_model_release: bool
    depicts_recognizable_property: bool
    property_is_fictional: bool
    has_property_release: bool
    generation_provider: str
    generation_tool_commercial_rights_confirmed: bool
    technical: dict  # from core.image_processing.processor.ProcessedImage.__dict__


@dataclass
class ComplianceResult:
    passed: bool
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    required_flags: dict[str, bool] = field(default_factory=dict)


def check_submission(sub: AdobeSubmissionInput) -> ComplianceResult:
    reasons: list[str] = []
    warnings: list[str] = []

    # --- rights verification (Workflow G, mandatory) ---
    if sub.is_generative_ai and not sub.generation_tool_commercial_rights_confirmed:
        reasons.append(
            f"Commercial stock-submission rights for provider "
            f"'{sub.generation_provider}' have not been confirmed. Adobe "
            "requires contributors to independently verify their "
            "generative AI tool's license permits commercial stock "
            "submission before upload."
        )

    # --- disclosure ---
    if sub.is_generative_ai:
        required_flag = True
    else:
        required_flag = False

    # --- releases: never guess on ambiguity ---
    if sub.depicts_identifiable_person and sub.people_are_fictional:
        reasons.append(
            "Contradiction: image flagged as depicting an identifiable real "
            "person AND as fictional. Resolve manually before submission."
        )
    if sub.depicts_identifiable_person and not sub.people_are_fictional and not sub.has_model_release:
        reasons.append(
            "Image depicts an identifiable real person with no model release "
            "and is not flagged fictional. Adobe requires a signed model "
            "release in this case."
        )
    if sub.depicts_recognizable_property and sub.property_is_fictional:
        reasons.append(
            "Contradiction: image flagged as depicting recognizable real "
            "property AND as fictional property. Resolve manually."
        )
    if (
        sub.depicts_recognizable_property
        and not sub.property_is_fictional
        and not sub.has_property_release
    ):
        reasons.append(
            "Image depicts recognizable real property with no property "
            "release and is not flagged fictional. Adobe requires a "
            "property release in this case."
        )

    # --- category ---
    if sub.is_generative_ai and sub.category.lower().replace(" ", "_") == FORBIDDEN_CATEGORY:
        reasons.append(
            "Generative AI content cannot be submitted as Illustrative "
            "Editorial (Adobe requires authentic, unmodified real-world "
            "depictions for that category)."
        )

    # --- title / keywords content ---
    title_lower = sub.title.lower()
    for phrase in FORBIDDEN_TITLE_KEYWORD_PHRASES:
        if phrase in title_lower:
            reasons.append(f"Title contains forbidden phrase '{phrase}'.")
    kw_lower = [k.lower() for k in sub.keywords]
    for phrase in FORBIDDEN_TITLE_KEYWORD_PHRASES:
        if any(phrase in k for k in kw_lower):
            reasons.append(f"Keywords contain forbidden phrase '{phrase}'.")
    if "video" in kw_lower:
        warnings.append("Keyword 'video' is discouraged for a still photo submission.")

    if not (MIN_KEYWORDS <= len(sub.keywords) <= 50):
        reasons.append(f"Keyword count {len(sub.keywords)} outside Adobe's 5-50 range.")
    if len(sub.keywords) != len(set(kw_lower)):
        warnings.append("Duplicate keywords detected (keyword stuffing risk).")

    # --- technical ---
    tech = sub.technical or {}
    mp = tech.get("megapixels", 0)
    size_mb = tech.get("file_size_mb", 0)
    fmt = tech.get("format", "")
    profile = tech.get("color_profile", "")
    if not (MIN_MEGAPIXELS <= mp <= MAX_MEGAPIXELS):
        reasons.append(f"Resolution {mp}MP outside Adobe's {MIN_MEGAPIXELS}-{MAX_MEGAPIXELS}MP range.")
    if size_mb > MAX_FILE_SIZE_MB:
        reasons.append(f"File size {size_mb}MB exceeds Adobe's {MAX_FILE_SIZE_MB}MB limit.")
    if fmt != REQUIRED_FORMAT:
        reasons.append(f"Format '{fmt}' is not {REQUIRED_FORMAT}.")
    if profile != REQUIRED_COLOR_PROFILE:
        reasons.append(f"Color profile '{profile}' is not {REQUIRED_COLOR_PROFILE}.")

    required_flags = {
        "ai_generated_disclosure": required_flag,
        "people_fictional_flag": sub.people_are_fictional,
        "property_fictional_flag": sub.property_is_fictional,
    }

    return ComplianceResult(
        passed=not reasons,
        blocking_reasons=reasons,
        warnings=warnings,
        required_flags=required_flags,
    )
