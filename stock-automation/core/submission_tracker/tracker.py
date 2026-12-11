"""Submission tracking + idempotency/resume support, shared by both skills.

Backed by a per-marketplace SQLite file under reports/. Every image that
enters the pipeline gets one row the moment it is generated, and the row
is updated in place as it moves through QC -> processing -> metadata ->
compliance -> upload. This is what makes `/generate_adobe` and
`/generate_envato` resumable: before generating anything new for a
niche, the skill queries this tracker for already-produced shots and
skips them instead of duplicating work or re-uploading.

Never call `record_upload_result` with a fabricated status — statuses
other than "not_attempted"/"skipped_by_policy" must correspond to an
actual upload attempt the automation made.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from core.common.paths import REPORTS_DIR

VALID_STATUSES = (
    "generated",
    "qc_passed",
    "qc_failed",
    "qc_regenerating",
    "processed",
    "metadata_ready",
    "compliance_passed",
    "compliance_blocked",
    "upload_pending_auth",
    "upload_in_progress",
    "uploaded",
    "upload_failed",
    "approved",
    "rejected",
    "skipped_by_policy",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
    image_id TEXT PRIMARY KEY,
    marketplace TEXT NOT NULL,
    niche TEXT NOT NULL,
    collection TEXT NOT NULL,
    shot_id TEXT NOT NULL,
    file_path TEXT,
    title TEXT,
    keywords_json TEXT,
    status TEXT NOT NULL,
    rejection_reason TEXT,
    marketplace_url TEXT,
    marketplace_asset_id TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_submissions_niche ON submissions(marketplace, niche);
CREATE INDEX IF NOT EXISTS idx_submissions_status ON submissions(marketplace, status);
"""


def _db_path(marketplace: str) -> Path:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    return REPORTS_DIR / f"submissions_{marketplace}.sqlite3"


@contextmanager
def _conn(marketplace: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(_db_path(marketplace))
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


@dataclass
class SubmissionRecord:
    image_id: str
    marketplace: str
    niche: str
    collection: str
    shot_id: str
    status: str
    file_path: str | None = None
    title: str | None = None
    keywords: list[str] | None = None
    rejection_reason: str | None = None
    marketplace_url: str | None = None
    marketplace_asset_id: str | None = None


def upsert(record: SubmissionRecord) -> None:
    if record.status not in VALID_STATUSES:
        raise ValueError(f"Invalid status '{record.status}', must be one of {VALID_STATUSES}")
    with _conn(record.marketplace) as conn:
        conn.execute(
            """
            INSERT INTO submissions
                (image_id, marketplace, niche, collection, shot_id, file_path,
                 title, keywords_json, status, rejection_reason,
                 marketplace_url, marketplace_asset_id, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ','now'))
            ON CONFLICT(image_id) DO UPDATE SET
                status=excluded.status,
                file_path=COALESCE(excluded.file_path, submissions.file_path),
                title=COALESCE(excluded.title, submissions.title),
                keywords_json=COALESCE(excluded.keywords_json, submissions.keywords_json),
                rejection_reason=excluded.rejection_reason,
                marketplace_url=COALESCE(excluded.marketplace_url, submissions.marketplace_url),
                marketplace_asset_id=COALESCE(excluded.marketplace_asset_id, submissions.marketplace_asset_id),
                updated_at=strftime('%Y-%m-%dT%H:%M:%SZ','now')
            """,
            (
                record.image_id, record.marketplace, record.niche, record.collection,
                record.shot_id, record.file_path, record.title,
                json.dumps(record.keywords) if record.keywords else None,
                record.status, record.rejection_reason, record.marketplace_url,
                record.marketplace_asset_id,
            ),
        )


def get(marketplace: str, image_id: str) -> dict | None:
    with _conn(marketplace) as conn:
        row = conn.execute(
            "SELECT * FROM submissions WHERE image_id = ?", (image_id,)
        ).fetchone()
        return dict(row) if row else None


def niches_already_produced(marketplace: str) -> set[str]:
    """Used by the niche scorer to avoid re-picking a niche whose
    collection already exists, so re-running the command doesn't
    duplicate work."""
    with _conn(marketplace) as conn:
        rows = conn.execute(
            "SELECT DISTINCT niche FROM submissions WHERE marketplace = ? "
            "AND status NOT IN ('qc_failed', 'compliance_blocked', 'upload_failed')",
            (marketplace,),
        ).fetchall()
        return {r["niche"] for r in rows}


def shots_pending_for_collection(marketplace: str, collection: str) -> list[dict]:
    """Rows for a collection that have not reached a terminal state —
    used to resume an interrupted run instead of regenerating everything."""
    with _conn(marketplace) as conn:
        rows = conn.execute(
            "SELECT * FROM submissions WHERE marketplace = ? AND collection = ? "
            "AND status NOT IN ('uploaded', 'approved', 'rejected', 'skipped_by_policy')",
            (marketplace, collection),
        ).fetchall()
        return [dict(r) for r in rows]


def summary(marketplace: str) -> dict:
    with _conn(marketplace) as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) as n FROM submissions WHERE marketplace = ? GROUP BY status",
            (marketplace,),
        ).fetchall()
        return {r["status"]: r["n"] for r in rows}


def all_records(marketplace: str, collection: str | None = None) -> list[dict]:
    with _conn(marketplace) as conn:
        if collection:
            rows = conn.execute(
                "SELECT * FROM submissions WHERE marketplace = ? AND collection = ? ORDER BY created_at",
                (marketplace, collection),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM submissions WHERE marketplace = ? ORDER BY created_at",
                (marketplace,),
            ).fetchall()
        return [dict(r) for r in rows]
