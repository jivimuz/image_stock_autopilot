"""Tests for core.compliance.vecteezy_rules, scorer vecteezy rules, and Vecteezy CSV export."""
from __future__ import annotations

import csv
from pathlib import Path

from core.compliance.vecteezy_rules import VecteezySubmissionInput, check_submission
from core.metadata.generator import ImageMetadata, save_vecteezy_csv
from core.niche_research.scorer import NicheCandidate, check_marketplace_niche_rules


def _sample_keywords(n: int = 24) -> list[str]:
    return [f"keyword{i}" for i in range(1, n + 1)]


def _valid_vector_sub(**overrides) -> VecteezySubmissionInput:
    base = dict(
        title="Minimalist Botanical Olive Branch Logo Emblem",
        description="Clean minimalist olive branch crest vector illustration.",
        keywords=_sample_keywords(24),
        asset_type="vector",
        is_ai_generated=False,
        ai_software="",
        is_editorial=False,
        provenance_verified=True,
        has_commercial_rights=True,
        depicts_identifiable_person=False,
        has_model_release=False,
        depicts_recognizable_property=False,
        has_property_release=False,
        technical={"megapixels": 6.0, "file_size_mb": 0.4, "format": "JPEG", "color_profile": "sRGB"},
    )
    base.update(overrides)
    return VecteezySubmissionInput(**base)


def test_vecteezy_valid_original_vector_passes():
    res = check_submission(_valid_vector_sub())
    assert res.passed is True
    assert res.blocking_reasons == []
    assert res.required_flags["ai_generated_checkbox"] is False


def test_vecteezy_valid_disclosed_ai_image_passes():
    sub = _valid_vector_sub(
        asset_type="ai_image",
        is_ai_generated=True,
        ai_software="Nano Banana",
        technical={"megapixels": 6.0, "file_size_mb": 2.5, "format": "JPEG", "color_profile": "sRGB"},
    )
    res = check_submission(sub)
    assert res.passed is True
    assert res.required_flags["ai_generated_checkbox"] is True
    assert res.required_flags["ai_software"] == "Nano Banana"


def test_vecteezy_ai_without_software_blocked():
    sub = _valid_vector_sub(asset_type="ai_image", is_ai_generated=True, ai_software="")
    res = check_submission(sub)
    assert res.passed is False
    assert any("ai_software" in r for r in res.blocking_reasons)


def test_vecteezy_ai_editorial_blocked():
    sub = _valid_vector_sub(
        asset_type="ai_image",
        is_ai_generated=True,
        ai_software="Imagen",
        is_editorial=True,
        description="Editorial scene.",
    )
    res = check_submission(sub)
    assert res.passed is False
    assert any("Editorial" in r for r in res.blocking_reasons)


def test_vecteezy_title_length_and_keyword_count_enforced():
    long_title = "A" * 105
    sub = _valid_vector_sub(title=long_title, keywords=_sample_keywords(10))
    res = check_submission(sub)
    assert res.passed is False
    assert any("100 characters" in r for r in res.blocking_reasons)
    assert any("20-30" in r for r in res.blocking_reasons)


def test_vecteezy_niche_rules():
    good = NicheCandidate(
        name="Minimalist Logo Emblems",
        category="Vectors",
        asset_type="vector",
        scores={
            "demand": 88,
            "competition_opportunity": 74,
            "commercial_usefulness": 90,
            "visual_differentiation": 85,
            "production_feasibility": 90,
        },
    )
    assert check_marketplace_niche_rules(good, "vecteezy") == []

    bad = NicheCandidate(
        name="Low Demand Generic",
        category="Vectors",
        asset_type="vector",
        scores={
            "demand": 60,
            "competition_opportunity": 50,
            "commercial_usefulness": 70,
            "visual_differentiation": 70,
            "production_feasibility": 70,
        },
    )
    violations = check_marketplace_niche_rules(bad, "vecteezy")
    assert len(violations) == 2


def test_save_vecteezy_csv(tmp_path: Path):
    item = ImageMetadata(
        image_id="vecteezy-001",
        shot_id="vecteezy-001",
        title="Minimalist Cat Silhouette Logo",
        description="Clean cat silhouette vector emblem.",
        keywords=_sample_keywords(22),
        category="Vectors",
        is_ai_generated=False,
        commercial_use_case="Brand logo",
        extra={"ai_software": "", "editorial": False},
    )
    csv_path = tmp_path / "metadata_vecteezy.csv"
    save_vecteezy_csv([item], {"vecteezy-001": "vecteezy-001.jpg"}, csv_path)
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["Filename", "Title", "Description", "Keywords", "AI Generated", "AI Software", "Editorial"]
    assert rows[1][0] == "vecteezy-001.jpg"
    assert rows[1][4] == "no"
