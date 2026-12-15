"""Magnific Contributor (formerly Freepik Contributor) compliance rules.

Sourced from Magnific Contributor guidelines:
  https://contributor.magnific.com/
  https://contributor.magnific.com/access-request

Key rules enforced before any upload is attempted:
 - Contributor access must be approved (`contributor_approved=True`); accounts
   still on `/access-request` are blocked until approved by Magnific.
 - Vectors: EPS file (<= 80 MB, RGB) paired with a companion JPEG preview
   having the EXACT same basename (e.g., `item-001.eps` + `item-001.jpg`),
   preview 4-100 MP, 2000-10000 px per side, sRGB.
 - Standalone Photos / Illustrations: JPEG/JPG (sRGB, 4-100 MP, 2000-10000 px
   per side, <= 80 MB). Standalone PNG / SVG / AI are rejected in the standard
   contributor upload flow.
 - AI-Generated Content: Permitted when explicitly disclosed (`is_ai_generated=True`
   flagged via "Created by AI" / `_ai_generated` CSV tag + prompt/model info).
 - Metadata: English Title (35-100 chars recommended, max 100 chars, no file-type
   words or trademarks), 5-50 relevant English keywords, no duplicates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from core.metadata.generator import TRADEMARK_DENYLIST

MIN_MEGAPIXELS = 4.0
MAX_MEGAPIXELS = 100.0
MIN_SIDE_PX = 2000
MAX_SIDE_PX = 10000
MAX_EPS_MB = 80.0
MAX_JPEG_MB = 80.0
MAX_TITLE_CHARS = 100
MIN_KEYWORDS = 5
MAX_KEYWORDS = 50

SOURCE_URLS = (
    "https://contributor.magnific.com/",
    "https://contributor.magnific.com/access-request",
)


@dataclass
class MagnificSubmissionInput:
    title: str
    keywords: list[str]
    asset_type: str = "vector"  # "vector" | "photo" | "ai_image"
    file_name: str = ""
    companion_preview_name: str = ""  # required for vector EPS (exact same stem .jpg)
    is_ai_generated: bool = False
    ai_model: str = ""
    ai_prompt: str = ""
    contributor_approved: bool = False
    provenance_verified: bool = False
    has_commercial_rights: bool = False
    depicts_identifiable_person: bool = False
    has_model_release: bool = False
    depicts_recognizable_property: bool = False
    has_property_release: bool = False
    technical: dict = field(default_factory=dict)


@dataclass
class MagnificComplianceResult:
    passed: bool
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    required_flags: dict[str, object] = field(default_factory=dict)


def check_submission(sub: MagnificSubmissionInput) -> MagnificComplianceResult:
    reasons: list[str] = []
    warnings: list[str] = []

    # --- Contributor approval & ownership ---
    if not sub.contributor_approved:
        reasons.append(
            "Magnific Contributor access is not yet approved (complete "
            "https://contributor.magnific.com/access-request first)."
        )
    if not sub.provenance_verified:
        reasons.append("Provenance has not been verified for this Magnific submission.")
    if not sub.has_commercial_rights:
        reasons.append("Commercial stock-submission rights have not been confirmed.")

    # --- Releases ---
    if sub.depicts_identifiable_person and not sub.has_model_release:
        reasons.append("Asset depicts an identifiable person with no model release.")
    if sub.depicts_recognizable_property and not sub.has_property_release:
        reasons.append("Asset depicts recognizable private property with no property release.")

    # --- AI disclosure ---
    if sub.is_ai_generated and not sub.ai_model.strip():
        warnings.append("Specify ai_model (and ai_prompt) for transparent Magnific AI metadata.")

    # --- Title & keywords ---
    title_s = sub.title.strip()
    if not title_s:
        reasons.append("Title is empty.")
    if len(title_s) > MAX_TITLE_CHARS:
        reasons.append(f"Title ({len(title_s)} chars) exceeds Magnific's {MAX_TITLE_CHARS}-char limit.")
    if 0 < len(title_s) < 35:
        warnings.append("Magnific recommends descriptive English titles between 35 and 100 characters.")

    kw_clean = [k.strip() for k in sub.keywords if k.strip()]
    kw_lower = [k.lower() for k in kw_clean]
    if not (MIN_KEYWORDS <= len(kw_clean) <= MAX_KEYWORDS):
        reasons.append(f"Keyword count ({len(kw_clean)}) outside Magnific's {MIN_KEYWORDS}-{MAX_KEYWORDS} range.")
    if len(kw_clean) != len(set(kw_lower)):
        reasons.append("Duplicate keywords detected.")

    combined_l = f"{title_s.lower()} {' '.join(kw_lower)}"
    for tm in TRADEMARK_DENYLIST:
        if tm in combined_l:
            reasons.append(f"Possible trademark reference '{tm}' — remove before submitting to Magnific.")

    # --- Format & companion EPS+JPG pairing ---
    kind = (sub.asset_type or "vector").strip().lower()
    tech = sub.technical or {}
    mp = float(tech.get("megapixels", 0) or 0)
    width = int(tech.get("width", 0) or 0)
    height = int(tech.get("height", 0) or 0)
    size_mb = float(tech.get("file_size_mb", 0) or 0)
    fmt = str(tech.get("format", "")).upper()

    if kind == "vector":
        if fmt != "EPS":
            reasons.append(f"Magnific vector submissions require EPS format, got '{fmt}'.")
        if size_mb > MAX_EPS_MB:
            reasons.append(f"EPS file size {size_mb}MB exceeds Magnific's {MAX_EPS_MB}MB limit.")
        if not sub.companion_preview_name.strip():
            reasons.append(
                "Magnific vector EPS submissions require a companion JPEG preview "
                "with the exact same filename stem (e.g., item.eps + item.jpg)."
            )
        elif sub.file_name:
            eps_stem = Path(sub.file_name).stem
            jpg_p = Path(sub.companion_preview_name)
            if jpg_p.suffix.lower() not in (".jpg", ".jpeg"):
                reasons.append("Companion preview must be a .jpg/.jpeg file.")
            if jpg_p.stem != eps_stem:
                reasons.append(
                    f"Companion preview stem '{jpg_p.stem}' must match EPS stem '{eps_stem}'."
                )
    else:
        if fmt not in ("JPEG", "JPG"):
            reasons.append(f"Magnific photo/AI submissions require JPEG format (PNG not accepted), got '{fmt}'.")
        if size_mb > MAX_JPEG_MB:
            reasons.append(f"JPEG file size {size_mb}MB exceeds Magnific's {MAX_JPEG_MB}MB limit.")

    if not (MIN_MEGAPIXELS <= mp <= MAX_MEGAPIXELS):
        reasons.append(f"Preview/image resolution {mp}MP outside Magnific's {MIN_MEGAPIXELS}-{MAX_MEGAPIXELS}MP range.")
    if width and (width < MIN_SIDE_PX or width > MAX_SIDE_PX):
        reasons.append(f"Width {width}px outside Magnific's {MIN_SIDE_PX}-{MAX_SIDE_PX}px range.")
    if height and (height < MIN_SIDE_PX or height > MAX_SIDE_PX):
        reasons.append(f"Height {height}px outside Magnific's {MIN_SIDE_PX}-{MAX_SIDE_PX}px range.")

    return MagnificComplianceResult(
        passed=not reasons,
        blocking_reasons=reasons,
        warnings=warnings,
        required_flags={
            "created_by_ai": sub.is_ai_generated,
            "ai_model": sub.ai_model.strip() if sub.is_ai_generated else "",
            "requires_eps_jpg_pair": kind == "vector",
        },
    )
