from core.compliance.adobe_rules import AdobeSubmissionInput, check_submission

GOOD_TECH = {"megapixels": 6.0, "file_size_mb": 5.0, "format": "JPEG", "color_profile": "sRGB"}


def make_sub(**overrides):
    base = dict(
        title="Professional using laptop at home office desk",
        keywords=["remote work", "home office", "laptop", "freelancer", "productivity"],
        category="People", is_generative_ai=True, depicts_identifiable_person=False,
        people_are_fictional=True, has_model_release=False, depicts_recognizable_property=False,
        property_is_fictional=True, has_property_release=False, generation_provider="openai",
        generation_tool_commercial_rights_confirmed=True, technical=dict(GOOD_TECH),
    )
    base.update(overrides)
    return AdobeSubmissionInput(**base)


def test_valid_submission_passes():
    result = check_submission(make_sub())
    assert result.passed, result.blocking_reasons


def test_blocks_when_commercial_rights_unconfirmed():
    result = check_submission(make_sub(generation_tool_commercial_rights_confirmed=False))
    assert not result.passed
    assert any("commercial stock-submission rights" in r.lower() for r in result.blocking_reasons)


def test_blocks_identifiable_person_without_release():
    result = check_submission(make_sub(depicts_identifiable_person=True, people_are_fictional=False, has_model_release=False))
    assert not result.passed
    assert any("model release" in r for r in result.blocking_reasons)


def test_blocks_contradictory_person_flags():
    result = check_submission(make_sub(depicts_identifiable_person=True, people_are_fictional=True))
    assert not result.passed
    assert any("Contradiction" in r for r in result.blocking_reasons)


def test_blocks_generative_ai_title_phrase():
    result = check_submission(make_sub(title="AI Generated worker at desk"))
    assert not result.passed


def test_blocks_illustrative_editorial_category_for_ai():
    result = check_submission(make_sub(category="Illustrative Editorial"))
    assert not result.passed
    assert any("Illustrative Editorial" in r for r in result.blocking_reasons)


def test_blocks_resolution_out_of_range():
    tech = dict(GOOD_TECH, megapixels=1.0)
    result = check_submission(make_sub(technical=tech))
    assert not result.passed


def test_blocks_oversized_file():
    tech = dict(GOOD_TECH, file_size_mb=50.0)
    result = check_submission(make_sub(technical=tech))
    assert not result.passed
