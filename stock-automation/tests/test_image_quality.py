from PIL import Image

from core.image_quality.qc import (
    REQUIRED_SEMANTIC_CATEGORIES,
    build_quality_report,
    check_near_duplicates,
    run_technical_checks,
    validate_semantic_review,
)


def _good_semantic_review():
    return {cat: {"passed": True, "notes": "ok"} for cat in REQUIRED_SEMANTIC_CATEGORIES}


def test_technical_check_passes_for_valid_image(tmp_path):
    path = tmp_path / "ok.png"
    Image.new("RGB", (2500, 2000)).save(path)  # 5MP
    result = run_technical_checks(path)
    assert result.passed
    assert result.megapixels == 5.0


def test_technical_check_fails_low_resolution(tmp_path):
    path = tmp_path / "small.png"
    Image.new("RGB", (100, 100)).save(path)
    result = run_technical_checks(path)
    assert not result.passed
    assert any("too low" in f for f in result.failures)


def test_technical_check_fails_corrupt_file(tmp_path):
    path = tmp_path / "corrupt.png"
    path.write_bytes(b"not an image")
    result = run_technical_checks(path)
    assert not result.passed


def test_semantic_review_missing_category_fails():
    review = _good_semantic_review()
    del review["hands_and_fingers"]
    problems = validate_semantic_review(review)
    assert any("hands_and_fingers" in p for p in problems)


def test_semantic_review_failed_category_needs_notes():
    review = _good_semantic_review()
    review["faces_and_eyes"] = {"passed": False}  # no notes
    problems = validate_semantic_review(review)
    assert any("faces_and_eyes" in p for p in problems)


def test_build_quality_report_passes_when_everything_passes(tmp_path):
    path = tmp_path / "ok.png"
    Image.new("RGB", (2500, 2000)).save(path)
    report = build_quality_report(path, "shot1", _good_semantic_review())
    assert report.passed
    assert report.rejection_reasons == []


def test_build_quality_report_fails_on_semantic_rejection(tmp_path):
    path = tmp_path / "ok.png"
    Image.new("RGB", (2500, 2000)).save(path)
    review = _good_semantic_review()
    review["hands_and_fingers"] = {"passed": False, "notes": "six fingers visible"}
    report = build_quality_report(path, "shot1", review)
    assert not report.passed
    assert any("six fingers" in r for r in report.rejection_reasons)


def test_near_duplicate_detection():
    hashes = {"a": "00" * 20, "b": "00" * 20, "c": "ff" * 20}
    conflicts = check_near_duplicates(hashes, threshold_bits=8)
    pairs = {(c[0], c[1]) for c in conflicts}
    assert ("a", "b") in pairs
    assert ("a", "c") not in pairs
