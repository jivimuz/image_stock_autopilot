import csv

from core.metadata.generator import ImageMetadata, save_shutterstock_csv


def make_meta(**overrides):
    base = dict(
        image_id="i1", shot_id="s1", title="Professional at a sunlit desk",
        description="A professional works at a desk in natural light.",
        keywords=["remote work", "home office", "laptop", "freelancer", "productivity"],
        category="People", commercial_use_case="blog hero image",
    )
    base.update(overrides)
    return ImageMetadata(**base)


def test_valid_metadata_has_no_problems():
    assert make_meta().validate() == []


def test_rejects_too_few_keywords():
    problems = make_meta(keywords=["only", "two"]).validate()
    assert any("keywords outside" in p for p in problems)


def test_rejects_duplicate_keywords():
    problems = make_meta(keywords=["a", "a", "b", "c", "d"]).validate()
    assert any("duplicate" in p for p in problems)


def test_rejects_generative_ai_phrase_in_title():
    problems = make_meta(title="Generative AI portrait of a worker").validate()
    assert any("forbidden phrase" in p for p in problems)


def test_rejects_trademark_reference():
    problems = make_meta(title="Worker using an Apple laptop").validate()
    assert any("trademark" in p for p in problems)


def test_rejects_empty_commercial_use_case():
    problems = make_meta(commercial_use_case="").validate()
    assert any("commercial_use_case" in p for p in problems)


def test_save_shutterstock_csv_format(tmp_path):
    item = make_meta(
        keywords=["remote work", "home office", "laptop", "desk", "productivity", "workspace", "business"],
        category="Business/Finance",
        extra={"categories": ["Business/Finance", "Interiors"], "editorial": False, "mature_content": False, "illustration": False},
    )
    csv_path = tmp_path / "metadata_shutterstock.csv"
    save_shutterstock_csv([item], {"i1": "shot_01.jpg"}, csv_path)
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0] == ["Filename", "Description", "Keywords", "Categories", "Editorial", "Mature content", "Illustration"]
    assert rows[1][0] == "shot_01.jpg"
    assert rows[1][3] == "Business/Finance,Interiors"
    assert rows[1][4:] == ["no", "no", "no"]
