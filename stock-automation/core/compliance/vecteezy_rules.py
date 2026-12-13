"""Vecteezy contributor compliance rules.

Sourced from Vecteezy's official contributor documentation:
  https://contributors.vecteezy.com/
  https://support.vecteezy.com/hc/en-us/sections/360004969012-Submission-Guidelines

Key rules enforced before any upload is attempted:
 - Vectors (EPS 10 / SVG / high-res raster illustrations) and Photos (JPEG, sRGB)
   are supported; AI-generated assets are permitted ONLY when explicitly disclosed
   (`is_ai_generated=True` + non-empty `ai_software` name) and NEVER as Editorial.
 - Technical limits:
     * Photos / raster JPEGs: 4.0-50.0 MP, JPEG, sRGB, <= 50 MB.
     * Vectors (EPS / SVG): 3.0-25.0 MP artboard equivalent (recommended >= 4.0 MP),
       <= 50 MB, RGB or CMYK, fonts outlined.
 - Metadata rules (strictly enforced by Vecteezy reviewers):
     * Title: non-empty, unique, under 100 characters, no forbidden AI/prompt
       phrases, no trademark names, no trailing/excessive punctuation (.,;!).
     * Keywords: 20-30 relevant English keywords (Vecteezy search indexes ONLY
       keywords, not titles or descriptions), no duplicates.
     * Description: optional for commercial files, required for Editorial.
 - Releases: identifiable real people require a model release; recognizable
   private property requires a property release.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MIN_PHOTO_MEGAPIXELS = 4.0
MAX_PHOTO_MEGAPIXELS = 50.0
MIN_VECTOR_MEGAPIXELS = 3.0
MAX_VECTOR_MEGAPIXELS = 25.0
MAX_FILE_SIZE_MB = 50.0
ALLOWED_PHOTO_FORMATS = ("JPEG", "JPG")
ALLOWED_VECTOR_FORMATS = ("EPS", "SVG", "JPEG", "JPG")
ALLOWED_COLOR_PROFILES = ("sRGB", "RGB", "CMYK")

MAX_TITLE_CHARS = 100
MIN_KEYWORDS = 20
MAX_KEYWORDS = 30

FORBIDDEN_TITLE_KEYWORD_PHRASES = (
    "generative ai",
    "ai generated",
    "ai-generated",
    "midjourney",
    "dall-e",
    "dall·e",
    "stable diffusion",
    "firefly",
    "imagen",
)

FORBIDDEN_TITLE_PUNCTUATION = (".", ",", ";", "!")

SOURCE_URLS = (
    "https://contributors.vecteezy.com/portfolio/upload",
    "https://support.vecteezy.com/hc/en-us/sections/360004969012-Submission-Guidelines",
)


@dataclass
class VecteezySubmissionInput:
    title: str
    keywords: list[str]
    asset_type: str = "vector"  # "vector" | "photo" | "ai_image"
    description: str = ""
    is_ai_generated: bool = False
    ai_software: str = ""
    is_editorial: bool = False
    provenance_verified: bool = False
    has_commercial_rights: bool = False
    depicts_identifiable_person: bool = False
    has_model_release: bool = False
    depicts_recognizable_property: bool = False
    has_property_release: bool = False
    technical: dict = field(default_factory=dict)


@dataclass
class VecteezyComplianceResult:
    passed: bool
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    required_flags: dict[str, object] = field(default_factory=dict)


def check_submission(sub: VecteezySubmissionInput) -> VecteezyComplianceResult:
    reasons: list[str] = []
    warnings: list[str] = []

    # --- Ownership & rights ---
    if not sub.provenance_verified:
        reasons.append(
            "Provenance has not been verified. Confirm original authorship or "
            "valid commercial AI generation rights before uploading to Vecteezy."
        )
    if not sub.has_commercial_rights:
        reasons.append(
            "Commercial stock-submission rights have not been confirmed."
        )

    # --- AI-generated disclosure & editorial rules ---
    if sub.is_ai_generated:
        if not sub.ai_software.strip():
            reasons.append(
                "Vecteezy requires selecting the AI software used when "
                "is_ai_generated=True (set non-empty ai_software)."
            )
        if sub.is_editorial:
            reasons.append(
                "AI-generated files are not eligible for Vecteezy's Editorial collection."
            )

    if sub.is_editorial and not sub.description.strip():
        reasons.append(
            "Vecteezy requires a factual Description (location/date/context) for Editorial assets."
        )

    # --- Releases ---
    if sub.depicts_identifiable_person and not sub.has_model_release:
        reasons.append(
            "Asset depicts an identifiable real person with no model release."
        )
    if sub.depicts_recognizable_property and not sub.has_property_release:
        reasons.append(
            "Asset depicts recognizable real property with no property release."
        )

    # --- Title validation ---
    title_stripped = sub.title.strip()
    title_lower = title_stripped.lower()
    if not title_stripped:
        reasons.append("Title is empty.")
    if len(title_stripped) >= MAX_TITLE_CHARS:
        reasons.append(
            f"Title length ({len(title_stripped)} chars) must be under "
            f"{MAX_TITLE_CHARS} characters for Vecteezy."
        )
    bad_punct = [p for p in FORBIDDEN_TITLE_PUNCTUATION if p in title_stripped]
    if bad_punct:
        warnings.append(
            f"Vecteezy discourages punctuation {bad_punct} in titles; use clean Title Case words."
        )
    for phrase in FORBIDDEN_TITLE_KEYWORD_PHRASES:
        if phrase in title_lower:
            reasons.append(f"Title contains forbidden phrase '{phrase}'.")

    # --- Keywords validation (Vecteezy: 20-30 keywords, search indexes ONLY keywords) ---
    kw_clean = [k.strip() for k in sub.keywords if k.strip()]
    kw_lower = [k.lower() for k in kw_clean]
    if not (MIN_KEYWORDS <= len(kw_clean) <= MAX_KEYWORDS):
        reasons.append(
            f"Keyword count {len(kw_clean)} is outside Vecteezy's required "
            f"{MIN_KEYWORDS}-{MAX_KEYWORDS} range."
        )
    if len(kw_clean) != len(set(kw_lower)):
        reasons.append("Duplicate keywords detected (keyword stuffing).")
    for phrase in FORBIDDEN_TITLE_KEYWORD_PHRASES:
        if any(phrase in k for k in kw_lower):
            reasons.append(f"Keywords contain forbidden phrase '{phrase}'.")

    # --- Technical checks ---
    tech = sub.technical or {}
    mp = float(tech.get("megapixels", 0) or 0)
    size_mb = float(tech.get("file_size_mb", 0) or 0)
    fmt = str(tech.get("format", "")).upper()
    profile = str(tech.get("color_profile", ""))

    asset_kind = (sub.asset_type or "vector").strip().lower()
    if asset_kind == "vector":
        if not (MIN_VECTOR_MEGAPIXELS <= mp <= MAX_VECTOR_MEGAPIXELS):
            reasons.append(
                f"Vector resolution {mp}MP outside Vecteezy's "
                f"{MIN_VECTOR_MEGAPIXELS}-{MAX_VECTOR_MEGAPIXELS}MP range."
            )
        if fmt not in ALLOWED_VECTOR_FORMATS:
            reasons.append(
                f"Vector format '{fmt}' not in allowed formats {ALLOWED_VECTOR_FORMATS}."
            )
    else:
        if not (MIN_PHOTO_MEGAPIXELS <= mp <= MAX_PHOTO_MEGAPIXELS):
            reasons.append(
                f"Photo/AI image resolution {mp}MP outside Vecteezy's "
                f"{MIN_PHOTO_MEGAPIXELS}-{MAX_PHOTO_MEGAPIXELS}MP range."
            )
        if fmt not in ALLOWED_PHOTO_FORMATS:
            reasons.append(
                f"Photo/AI image format '{fmt}' must be JPEG."
            )
        if profile and profile != "sRGB":
            reasons.append(
                f"Photo/AI image color profile '{profile}' must be sRGB."
            )

    if size_mb > MAX_FILE_SIZE_MB:
        reasons.append(
            f"File size {size_mb}MB exceeds Vecteezy's {MAX_FILE_SIZE_MB}MB limit."
        )
    if profile and profile not in ALLOWED_COLOR_PROFILES:
        reasons.append(
            f"Color profile '{profile}' not in {ALLOWED_COLOR_PROFILES}."
        )

    required_flags = {
        "ai_generated_checkbox": sub.is_ai_generated,
        "ai_software": sub.ai_software.strip() if sub.is_ai_generated else "",
        "editorial": sub.is_editorial,
    }

    return VecteezyComplianceResult(
        passed=not reasons,
        blocking_reasons=reasons,
        warnings=warnings,
        required_flags=required_flags,
    )
