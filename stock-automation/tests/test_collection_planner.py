from core.collection_planner.planner import Collection, Shot


def make_shot(shot_id, subject="subject-a", composition="comp-a", angle="angle-a", use_case="use-a"):
    return Shot(
        shot_id=shot_id, subject=subject, use_case=use_case, composition=composition,
        camera_angle=angle, lighting="soft", negative_space="right", aspect_ratios=["3:2"],
        prompt="a prompt",
    )


def test_valid_collection_has_no_problems():
    shots = [
        make_shot("s1", use_case="use-1"),
        make_shot("s2", subject="subject-b", composition="comp-b", angle="angle-b", use_case="use-2"),
    ]
    col = Collection("niche", "cat", shots)
    assert col.validate(min_shots=2) == []


def test_duplicate_fingerprint_detected():
    shots = [make_shot("s1", use_case="use-1"), make_shot("s2", use_case="use-2")]
    col = Collection("niche", "cat", shots)
    problems = col.validate(min_shots=1)
    assert any("duplicates subject/composition/angle" in p for p in problems)


def test_duplicate_use_case_detected():
    shots = [
        make_shot("s1", use_case="same use case"),
        make_shot("s2", subject="subject-b", composition="comp-b", angle="angle-b", use_case="same use case"),
    ]
    col = Collection("niche", "cat", shots)
    problems = col.validate(min_shots=1)
    assert any("same commercial use case" in p for p in problems)


def test_min_shots_enforced():
    col = Collection("niche", "cat", [make_shot("s1")])
    problems = col.validate(min_shots=5)
    assert any("minimum is 5" in p for p in problems)
