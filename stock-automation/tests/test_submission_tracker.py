import importlib

import pytest


@pytest.fixture
def tracker(tmp_path, monkeypatch):
    import core.common.paths as paths_mod
    monkeypatch.setattr(paths_mod, "REPORTS_DIR", tmp_path)
    import core.submission_tracker.tracker as tracker_mod
    importlib.reload(tracker_mod)
    monkeypatch.setattr(tracker_mod, "REPORTS_DIR", tmp_path)
    yield tracker_mod


def test_upsert_and_get_roundtrip(tracker):
    rec = tracker.SubmissionRecord(
        image_id="img1", marketplace="adobe", niche="Remote Work", collection="Remote Work",
        shot_id="s1", status="generated",
    )
    tracker.upsert(rec)
    row = tracker.get("adobe", "img1")
    assert row["status"] == "generated"
    assert row["niche"] == "Remote Work"


def test_upsert_updates_existing_row(tracker):
    tracker.upsert(tracker.SubmissionRecord(
        image_id="img1", marketplace="adobe", niche="n", collection="c", shot_id="s1", status="generated",
    ))
    tracker.upsert(tracker.SubmissionRecord(
        image_id="img1", marketplace="adobe", niche="n", collection="c", shot_id="s1", status="qc_passed",
    ))
    row = tracker.get("adobe", "img1")
    assert row["status"] == "qc_passed"


def test_invalid_status_rejected(tracker):
    with pytest.raises(ValueError):
        tracker.upsert(tracker.SubmissionRecord(
            image_id="img1", marketplace="adobe", niche="n", collection="c", shot_id="s1",
            status="made_up_status",
        ))


def test_niches_already_produced_excludes_failed(tracker):
    tracker.upsert(tracker.SubmissionRecord(
        image_id="img1", marketplace="adobe", niche="Done Niche", collection="c", shot_id="s1", status="uploaded",
    ))
    tracker.upsert(tracker.SubmissionRecord(
        image_id="img2", marketplace="adobe", niche="Failed Niche", collection="c", shot_id="s2", status="qc_failed",
    ))
    produced = tracker.niches_already_produced("adobe")
    assert "Done Niche" in produced
    assert "Failed Niche" not in produced


def test_summary_counts_by_status(tracker):
    tracker.upsert(tracker.SubmissionRecord(image_id="a", marketplace="adobe", niche="n", collection="c", shot_id="s", status="generated"))
    tracker.upsert(tracker.SubmissionRecord(image_id="b", marketplace="adobe", niche="n", collection="c", shot_id="s", status="generated"))
    tracker.upsert(tracker.SubmissionRecord(image_id="c", marketplace="adobe", niche="n", collection="c", shot_id="s", status="uploaded"))
    summary = tracker.summary("adobe")
    assert summary["generated"] == 2
    assert summary["uploaded"] == 1
