"""Tests for core.compliance.etsy_rules, scorer etsy rules, and Etsy CSV export."""
from __future__ import annotations

import csv
from pathlib import Path

from core.compliance.etsy_rules import EtsyDigitalFile, EtsyListingInput, check_listing
from core.metadata.generator import ImageMetadata, save_etsy_csv
from core.niche_research.scorer import NicheCandidate, check_marketplace_niche_rules


def _sample_tags() -> list[str]:
    return [
        "botanical svg", "eco badge svg", "organic seal", "logo bundle", "minimalist svg",
        "packaging label", "small business", "cricut bundle", "vector clipart", "leaf emblem",
        "skincare logo", "instant download", "digital bundle",
    ]


def _valid_listing(**overrides) -> EtsyListingInput:
    base = dict(
        title="Minimalist Botanical Eco Badge SVG Bundle, 9 Organic Logo Seals EPS PNG, Instant Download",
        description="Instant digital download with 9 minimalist botanical vector badges in SVG, EPS 10, and PNG formats.",
        tags=_sample_tags(),
        price_usd=3.99,
        digital_files=[EtsyDigitalFile(filename="botanical-eco-badges.zip", file_size_mb=2.4)],
        listing_photos=["mockup-hero.jpg", "mockup-grid.jpg"],
        is_ai_generated=False,
        is_prompt_bundle=False,
        is_ai_instructional_guide=False,
        provenance_verified=True,
        has_commercial_rights=True,
    )
    base.update(overrides)
    return EtsyListingInput(**base)


def test_etsy_valid_vector_zip_listing_passes():
    res = check_listing(_valid_listing())
    assert res.passed is True
    assert res.blocking_reasons == []
    assert res.required_flags["price_usd"] == 3.99


def test_etsy_standalone_svg_blocked():
    listing = _valid_listing(
        digital_files=[EtsyDigitalFile(filename="eco-badge.svg", file_size_mb=0.2)]
    )
    res = check_listing(listing)
    assert res.passed is False
    assert any(".zip" in r for r in res.blocking_reasons)


def test_etsy_oversized_file_and_long_filename_blocked():
    listing = _valid_listing(
        digital_files=[EtsyDigitalFile(filename=("a" * 72) + ".zip", file_size_mb=25.0)]
    )
    res = check_listing(listing)
    assert res.passed is False
    assert any("70-char" in r for r in res.blocking_reasons)
    assert any("20.0MB" in r for r in res.blocking_reasons)


def test_etsy_tag_length_and_count_enforced():
    listing = _valid_listing(
        tags=_sample_tags() + ["extra fourteenth tag!"]
    )
    res = check_listing(listing)
    assert res.passed is False
    assert any("13 tags" in r for r in res.blocking_reasons)
    assert any("20-char" in r for r in res.blocking_reasons)


def test_etsy_ai_disclosure_and_prohibited_ai_types():
    no_disc = _valid_listing(is_ai_generated=True)
    res1 = check_listing(no_disc)
    assert res1.passed is False
    assert any("AI disclosure" in r for r in res1.blocking_reasons)

    with_disc = _valid_listing(
        is_ai_generated=True,
        description="Created with AI assistance and curated by the seller. Instant digital download.",
    )
    assert check_listing(with_disc).passed is True

    prompt_bundle = _valid_listing(is_prompt_bundle=True)
    assert check_listing(prompt_bundle).passed is False

    ai_guide = _valid_listing(is_ai_instructional_guide=True)
    assert check_listing(ai_guide).passed is False


def test_etsy_niche_rules():
    good = NicheCandidate(
        name="Minimalist Botanical SVG Badge Bundle",
        category="Digital",
        asset_type="vector",
        scores={
            "demand": 92,
            "competition_opportunity": 76,
            "commercial_usefulness": 94,
            "visual_differentiation": 86,
            "production_feasibility": 92,
        },
    )
    assert check_marketplace_niche_rules(good, "etsy") == []


def test_save_etsy_csv(tmp_path: Path):
    item = ImageMetadata(
        image_id="etsy-bundle-001",
        shot_id="etsy-bundle-001",
        title="Minimalist Botanical SVG Bundle",
        description="9 organic eco badges in SVG, EPS, and PNG.",
        keywords=_sample_tags(),
        category="Digital",
        is_ai_generated=False,
        commercial_use_case="Small business packaging",
        extra={"price_usd": 3.99, "digital_files": ["botanical-eco-badges.zip"]},
    )
    csv_path = tmp_path / "metadata_etsy.csv"
    save_etsy_csv([item], {"etsy-bundle-001": "botanical-eco-badges.zip"}, csv_path)
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["Filename", "Title", "Description", "Tags", "Price USD", "Category", "Digital Files", "AI Disclosed"]
    assert rows[1][4] == "3.99"
    assert rows[1][7] == "no"
