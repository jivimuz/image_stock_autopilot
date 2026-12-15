"""Tests for core.compliance.magnific_rules, scorer magnific rules, and Magnific CSV export."""
from __future__ import annotations

import csv
from pathlib import Path

from core.compliance.magnific_rules import MagnificSubmissionInput, check_submission
from core.metadata.generator import ImageMetadata, save_magnific_csv
from core.niche_research.scorer import NicheCandidate, check_marketplace_niche_rules


def _valid_vector_sub(**overrides) -> MagnificSubmissionInput:
    base = dict(
        title="Cute Cel Shaded Yellow Chick Kawaii Cartoon Vector Mascot",
        keywords=["chick", "kawaii", "cartoon", "cute animal", "mascot", "illustration", "bird", "yellow"],
        asset_type="vector",
        file_name="kawaii-chick-001.eps",
        companion_preview_name="kawaii-chick-001.jpg",
        is_ai_generated=False,
        contributor_approved=True,
        provenance_verified=True,
        has_commercial_rights=True,
        technical={"megapixels": 6.0, "width": 3000, "height": 2000, "file_size_mb": 0.8, "format": "EPS"},
    )
    base.update(overrides)
    return MagnificSubmissionInput(**base)


def test_magnific_valid_eps_jpg_pair_passes():
    res = check_submission(_valid_vector_sub())
    assert res.passed is True
    assert res.blocking_reasons == []
    assert res.required_flags["requires_eps_jpg_pair"] is True


def test_magnific_unapproved_contributor_blocked():
    res = check_submission(_valid_vector_sub(contributor_approved=False))
    assert res.passed is False
    assert any("access-request" in r for r in res.blocking_reasons)


def test_magnific_mismatched_companion_preview_blocked():
    res = check_submission(_valid_vector_sub(companion_preview_name="different-name.jpg"))
    assert res.passed is False
    assert any("must match EPS stem" in r for r in res.blocking_reasons)


def test_magnific_standalone_png_blocked():
    sub = _valid_vector_sub(
        asset_type="photo",
        file_name="photo.png",
        companion_preview_name="",
        technical={"megapixels": 6.0, "width": 3000, "height": 2000, "file_size_mb": 2.0, "format": "PNG"},
    )
    res = check_submission(sub)
    assert res.passed is False
    assert any("PNG not accepted" in r for r in res.blocking_reasons)


def test_magnific_niche_rules():
    good = NicheCandidate(
        name="Cute Kawaii Clipart",
        category="Vectors",
        asset_type="vector",
        scores={
            "demand": 90, "competition_opportunity": 76,
            "commercial_usefulness": 92, "visual_differentiation": 88, "production_feasibility": 90,
        },
    )
    assert check_marketplace_niche_rules(good, "magnific") == []


def test_save_magnific_csv_appends_ai_tag(tmp_path: Path):
    item = ImageMetadata(
        image_id="ai-001",
        shot_id="ai-001",
        title="Cute Kawaii Rabbit Illustration on Pastel Mint",
        description="Cute kawaii rabbit.",
        keywords=["rabbit", "kawaii", "cute", "cartoon", "illustration"],
        category="Vectors",
        is_ai_generated=True,
        commercial_use_case="Stickers",
        extra={"ai_model": "Nano Banana", "ai_prompt": "cute kawaii rabbit"},
    )
    csv_path = tmp_path / "metadata_magnific.csv"
    save_magnific_csv([item], {"ai-001": "ai-001.jpg"}, csv_path)
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["File name", "Title", "Keywords", "Prompt", "Model"]
    assert "_ai_generated" in rows[1][2]
    assert rows[1][4] == "Nano Banana"
