"""Etsy Digital Downloads listing compliance rules.

Sourced from Etsy's Seller Handbook & Creativity Standards:
  https://www.etsy.com/your/shops/me/tools/listings/create
  https://help.etsy.com/hc/en-us/articles/115015628347-How-to-Manage-Digital-Listings

Key rules enforced before any listing upload is attempted:
 - Title: non-empty, <= 140 characters, no trademark names.
 - Tags: 1-13 tags, each <= 20 characters, no duplicates, no trademarks.
 - Digital files: 1-5 files, each <= 20 MB, filename <= 70 chars (alphanumeric,
   `.`, `_`, `-`), extension in accepted Etsy formats (`.zip`, `.pdf`, `.png`,
   `.jpg`, `.jpeg`, `.txt`, `.rtf`, `.stl`, `.epub`, `.mp3`, `.mp4`, `.mov`).
   Standalone `.svg`/`.eps`/`.ttf`/`.otf` MUST be packaged inside a `.zip`.
 - Listing mockup/preview images: at least 1 image (max 10) accurately showing
   the digital product buyers receive.
 - Price: > $0 (budget-friendly default under $5 when configured).
 - AI disclosure & Creativity Standards:
     * Original human-created vector/digital bundles are permitted.
     * If AI was used (`is_ai_generated=True`), AI MUST be disclosed explicitly
       in the listing description, and AI prompt bundles / AI-written functional
       guides are strictly prohibited.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from core.metadata.generator import TRADEMARK_DENYLIST

MAX_TITLE_CHARS = 140
MAX_TAGS = 13
MAX_TAG_CHARS = 20
MAX_DIGITAL_FILES = 5
MAX_FILE_SIZE_MB = 20.0
MAX_FILENAME_CHARS = 70
MAX_LISTING_PHOTOS = 10

ACCEPTED_DIGITAL_EXTENSIONS = (
    ".zip", ".pdf", ".png", ".jpg", ".jpeg", ".txt", ".rtf",
    ".stl", ".epub", ".mp3", ".mp4", ".mov",
)
FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
AI_DISCLOSURE_MARKERS = ("ai", "artificial intelligence", "ai-assisted", "ai generated", "ai-generated")

SOURCE_URLS = (
    "https://www.etsy.com/your/shops/me/tools/listings/create",
    "https://help.etsy.com/hc/en-us/articles/115015628347-How-to-Manage-Digital-Listings",
)


@dataclass
class EtsyDigitalFile:
    filename: str
    file_size_mb: float


@dataclass
class EtsyListingInput:
    title: str
    description: str
    tags: list[str]
    price_usd: float
    digital_files: list[EtsyDigitalFile] = field(default_factory=list)
    listing_photos: list[str] = field(default_factory=list)
    is_ai_generated: bool = False
    is_prompt_bundle: bool = False
    is_ai_instructional_guide: bool = False
    provenance_verified: bool = False
    has_commercial_rights: bool = False


@dataclass
class EtsyComplianceResult:
    passed: bool
    blocking_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    required_flags: dict[str, object] = field(default_factory=dict)


def check_listing(listing: EtsyListingInput) -> EtsyComplianceResult:
    reasons: list[str] = []
    warnings: list[str] = []

    # --- Ownership & rights ---
    if not listing.provenance_verified:
        reasons.append("Provenance has not been verified for this Etsy digital listing.")
    if not listing.has_commercial_rights:
        reasons.append("Commercial selling rights have not been confirmed.")

    # --- AI policy & Creativity Standards ---
    if listing.is_prompt_bundle:
        reasons.append("Etsy strictly prohibits selling AI prompt bundles.")
    if listing.is_ai_instructional_guide:
        reasons.append("Etsy prohibits AI-generated functional guides (patterns, recipes, instructions).")
    if listing.is_ai_generated:
        desc_l = listing.description.lower()
        if not any(m in desc_l for m in AI_DISCLOSURE_MARKERS):
            reasons.append(
                "Etsy requires explicit AI disclosure in the listing description when is_ai_generated=True."
            )

    # --- Title & description ---
    title_s = listing.title.strip()
    desc_s = listing.description.strip()
    if not title_s:
        reasons.append("Listing title is empty.")
    if len(title_s) > MAX_TITLE_CHARS:
        reasons.append(f"Title length ({len(title_s)} chars) exceeds Etsy's {MAX_TITLE_CHARS}-char limit.")
    if not desc_s:
        reasons.append("Listing description is empty.")

    # --- Tags (1-13, each <= 20 chars, no duplicates) ---
    tags_clean = [t.strip() for t in listing.tags if t.strip()]
    tags_lower = [t.lower() for t in tags_clean]
    if not tags_clean:
        reasons.append("At least 1 tag is required (recommend all 13 Etsy tags).")
    if len(tags_clean) > MAX_TAGS:
        reasons.append(f"Tag count ({len(tags_clean)}) exceeds Etsy's maximum of {MAX_TAGS} tags.")
    if len(tags_clean) < MAX_TAGS:
        warnings.append(f"Only {len(tags_clean)}/{MAX_TAGS} Etsy tags used; fill all 13 for best SEO.")
    if len(tags_clean) != len(set(tags_lower)):
        reasons.append("Duplicate tags detected.")
    for t in tags_clean:
        if len(t) > MAX_TAG_CHARS:
            reasons.append(f"Tag '{t}' ({len(t)} chars) exceeds Etsy's {MAX_TAG_CHARS}-char per-tag limit.")

    # --- Trademarks ---
    combined_l = f"{title_s.lower()} {desc_s.lower()} {' '.join(tags_lower)}"
    for tm in TRADEMARK_DENYLIST:
        if tm in combined_l:
            reasons.append(f"Possible trademark reference '{tm}' — remove before listing on Etsy.")

    # --- Digital files (1-5 files, <= 20 MB each, <= 70 char safe filename, accepted ext) ---
    if not listing.digital_files:
        reasons.append("At least 1 downloadable digital file is required (e.g., .zip bundle or .pdf).")
    if len(listing.digital_files) > MAX_DIGITAL_FILES:
        reasons.append(f"Digital file count ({len(listing.digital_files)}) exceeds Etsy's max of {MAX_DIGITAL_FILES}.")
    for df in listing.digital_files:
        fname = Path(df.filename).name
        ext = Path(fname).suffix.lower()
        if len(fname) > MAX_FILENAME_CHARS:
            reasons.append(f"Digital filename '{fname}' exceeds Etsy's {MAX_FILENAME_CHARS}-char limit.")
        if not FILENAME_RE.match(fname):
            reasons.append(
                f"Digital filename '{fname}' contains unsupported characters (use only A-Z, 0-9, ., _, -)."
            )
        if ext not in ACCEPTED_DIGITAL_EXTENSIONS:
            reasons.append(
                f"Digital file extension '{ext}' for '{fname}' is not natively accepted by Etsy "
                "(package .svg/.eps/.ttf/.otf inside a .zip archive)."
            )
        if df.file_size_mb > MAX_FILE_SIZE_MB:
            reasons.append(
                f"Digital file '{fname}' ({df.file_size_mb}MB) exceeds Etsy's {MAX_FILE_SIZE_MB}MB per-file limit."
            )

    # --- Listing photos / mockups ---
    if not listing.listing_photos:
        reasons.append("At least 1 listing preview/mockup photo is required.")
    if len(listing.listing_photos) > MAX_LISTING_PHOTOS:
        reasons.append(f"Listing photo count ({len(listing.listing_photos)}) exceeds Etsy's max of {MAX_LISTING_PHOTOS}.")

    # --- Price ---
    if listing.price_usd <= 0:
        reasons.append(f"Price (${listing.price_usd}) must be greater than $0.")

    return EtsyComplianceResult(
        passed=not reasons,
        blocking_reasons=reasons,
        warnings=warnings,
        required_flags={
            "digital_listing": True,
            "ai_disclosed_in_description": listing.is_ai_generated,
            "price_usd": round(float(listing.price_usd), 2),
        },
    )
