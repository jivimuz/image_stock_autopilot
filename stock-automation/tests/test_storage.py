import pytest

from core.common.storage import format_bytes, get_storage_status, reset_local_files


@pytest.fixture
def sample_storage(tmp_path):
    out = tmp_path / "output"
    rep = tmp_path / "reports"
    prof = tmp_path / ".browser_profiles"

    for mp in ("adobe", "envato", "shutterstock"):
        d = out / mp
        d.mkdir(parents=True, exist_ok=True)
        (d / ".gitkeep").write_text("", encoding="utf-8")

    (out / "adobe" / "batch1").mkdir()
    (out / "adobe" / "batch1" / "img1.jpg").write_bytes(b"a" * 2048)
    (out / "shutterstock" / "shot1.jpg").write_bytes(b"s" * 4096)

    rep.mkdir(parents=True, exist_ok=True)
    (rep / ".gitkeep").write_text("", encoding="utf-8")
    (rep / "submissions_adobe.sqlite3").write_bytes(b"d" * 1024)
    (rep / "audit_trail.jsonl").write_bytes(b"l" * 512)

    (prof / "adobe_stock").mkdir(parents=True, exist_ok=True)
    (prof / "adobe_stock" / "Cookies").write_bytes(b"c" * 3000)

    return out, rep, prof


def test_format_bytes():
    assert format_bytes(0) == "0 B"
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024) == "1.00 KB"
    assert format_bytes(1024 * 1024) == "1.00 MB"


def test_get_storage_status_all(sample_storage):
    out, rep, prof = sample_storage
    status = get_storage_status(output_dir=out, reports_dir=rep, browser_profiles_dir=prof)

    assert status["scope"] == "all"
    assert status["outputs"]["adobe"]["file_count"] == 1
    assert status["outputs"]["adobe"]["size_bytes"] == 2048
    assert status["outputs"]["shutterstock"]["file_count"] == 1
    assert status["outputs"]["shutterstock"]["size_bytes"] == 4096
    assert status["outputs"]["envato"]["file_count"] == 0
    assert status["reports"]["file_count"] == 2
    assert status["reports"]["size_bytes"] == 1536
    assert status["local_files_total"]["file_count"] == 4
    assert status["local_files_total"]["size_bytes"] == 2048 + 4096 + 1536
    assert status["browser_profiles"]["size_bytes"] == 3000
    assert status["grand_total_including_browser_profiles"]["size_bytes"] == 2048 + 4096 + 1536 + 3000


def test_get_storage_status_single_marketplace(sample_storage):
    out, rep, prof = sample_storage
    status = get_storage_status(
        marketplace="adobe", output_dir=out, reports_dir=rep, browser_profiles_dir=prof
    )
    assert status["scope"] == "adobe"
    assert list(status["outputs"].keys()) == ["adobe"]
    assert status["outputs"]["adobe"]["size_bytes"] == 2048
    assert status["reports"]["size_bytes"] == 1024
    assert status["browser_profiles"]["size_bytes"] == 3000


def test_reset_local_files_dry_run_preserves_everything(sample_storage):
    out, rep, prof = sample_storage
    res = reset_local_files(dry_run=True, output_dir=out, reports_dir=rep, browser_profiles_dir=prof)

    assert res["status"] == "dry_run"
    assert res["deleted_files"] == 4
    assert res["freed_bytes"] == 2048 + 4096 + 1536
    assert (out / "adobe" / "batch1" / "img1.jpg").exists()
    assert (rep / "submissions_adobe.sqlite3").exists()


def test_reset_local_files_deletes_outputs_and_reports_keeps_gitkeep_and_profiles(sample_storage):
    out, rep, prof = sample_storage
    res = reset_local_files(dry_run=False, output_dir=out, reports_dir=rep, browser_profiles_dir=prof)

    assert res["status"] == "reset_complete"
    assert res["deleted_files"] == 4
    assert res["freed_bytes"] == 2048 + 4096 + 1536
    assert not (out / "adobe" / "batch1").exists()
    assert not (out / "shutterstock" / "shot1.jpg").exists()
    assert not (rep / "submissions_adobe.sqlite3").exists()
    assert (out / "adobe" / ".gitkeep").exists()
    assert (rep / ".gitkeep").exists()
    assert (prof / "adobe_stock" / "Cookies").exists()


def test_reset_local_files_single_marketplace_and_keep_reports(sample_storage):
    out, rep, prof = sample_storage
    res = reset_local_files(
        marketplace="adobe",
        include_reports=False,
        output_dir=out,
        reports_dir=rep,
        browser_profiles_dir=prof,
    )
    assert res["deleted_files"] == 1
    assert res["freed_bytes"] == 2048
    assert not (out / "adobe" / "batch1").exists()
    assert (out / "shutterstock" / "shot1.jpg").exists()
    assert (rep / "submissions_adobe.sqlite3").exists()


def test_reset_local_files_including_browser_profiles(sample_storage):
    out, rep, prof = sample_storage
    res = reset_local_files(
        include_browser_profiles=True,
        output_dir=out,
        reports_dir=rep,
        browser_profiles_dir=prof,
    )
    assert res["deleted_files"] == 5
    assert res["freed_bytes"] == 2048 + 4096 + 1536 + 3000
    assert not (prof / "adobe_stock").exists()


def test_invalid_marketplace_raises(sample_storage):
    out, rep, prof = sample_storage
    with pytest.raises(ValueError):
        get_storage_status(marketplace="unknown", output_dir=out, reports_dir=rep, browser_profiles_dir=prof)
