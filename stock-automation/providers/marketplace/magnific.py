"""Magnific Contributor (formerly Freepik Contributor) upload automation.

Supports:
  - Browser portal inspection/upload at `https://contributor.magnific.com/`
    using a persistent Playwright Chromium profile (`.browser_profiles/magnific`).
  - SFTP endpoint metadata (`sftp://uploads.magnific.com`, port `60022`) for
    approved contributors.

Always enforces `core/compliance/magnific_rules.py` before attempting upload.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.common.logging_utils import audit_event, get_logger
from core.common.paths import PROJECT_ROOT
from core.compliance.magnific_rules import MagnificSubmissionInput, check_submission

logger = get_logger("magnific_upload")

CONTRIBUTOR_URL = "https://contributor.magnific.com/"
ACCESS_REQUEST_URL = "https://contributor.magnific.com/access-request"
SFTP_HOST = "uploads.magnific.com"
SFTP_PORT = 60022
BROWSER_PROFILE_DIR = PROJECT_ROOT / ".browser_profiles" / "magnific"


class MagnificLoginRequiredError(RuntimeError):
    """Raised when no authenticated Magnific Contributor session is present."""


class MagnificAccessNotApprovedError(RuntimeError):
    """Raised when the account is still on /access-request (pending contributor approval)."""


class MagnificComplianceBlockedError(RuntimeError):
    """Raised when a submission fails core/compliance/magnific_rules.py."""


class PlaywrightNotInstalledError(RuntimeError):
    pass


@dataclass
class MagnificUploadResult:
    file_path: str
    submission_title: str
    status: str  # "uploaded" | "upload_failed" | "login_required" | "access_not_approved" | "blocked_by_policy"
    portal_url: str | None = None
    error: str | None = None


def _import_playwright():
    try:
        from playwright.sync_api import TimeoutError as PWTimeoutError
        from playwright.sync_api import sync_playwright
        return sync_playwright, PWTimeoutError
    except ImportError as exc:
        raise PlaywrightNotInstalledError(
            "playwright is not installed. Run `pip install playwright && "
            "playwright install chromium` to enable Magnific browser automation."
        ) from exc


def ensure_login(headless: bool = False) -> None:
    """Open a real browser window against the persistent Magnific profile."""
    sync_playwright, _ = _import_playwright()
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        page.goto(CONTRIBUTOR_URL, wait_until="domcontentloaded")
        print("\n[generate-magnific] Complete login on contributor.magnific.com if prompted.\n")
        page.wait_for_timeout(5_000)
        context.close()


def upload_asset(
    submission: MagnificSubmissionInput,
    file_paths: list[str | Path],
    headless: bool = False,
    skill: str = "generate-magnific",
) -> MagnificUploadResult:
    """Validate compliance first, then upload asset(s) (e.g. EPS + JPG pair) to Magnific."""
    comp = check_submission(submission)
    if not comp.passed:
        raise MagnificComplianceBlockedError(
            "Magnific compliance gate blocked upload: " + "; ".join(comp.blocking_reasons)
        )

    resolved = [Path(fp) for fp in file_paths]
    for fp in resolved:
        if not fp.exists():
            raise FileNotFoundError(fp)

    sync_playwright, _ = _import_playwright()
    audit_event(skill, "upload", "magnific_upload_attempt_start", {
        "files": [str(fp) for fp in resolved], "title": submission.title,
    })

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        try:
            page.goto(CONTRIBUTOR_URL, wait_until="domcontentloaded", timeout=60_000)
            url = (page.url or "").lower()
            if "access-request" in url:
                raise MagnificAccessNotApprovedError(
                    "Account is on /access-request — contributor application must be approved first."
                )
            if "login" in url or "sign" in url:
                raise MagnificLoginRequiredError("Not logged in to contributor.magnific.com.")

            file_input = page.locator("input[type='file']").first
            file_input.set_input_files([str(fp) for fp in resolved])
            page.wait_for_timeout(3_000)
            return MagnificUploadResult(
                file_path=str(resolved[0]),
                submission_title=submission.title,
                status="uploaded",
                portal_url=page.url,
            )
        except (MagnificLoginRequiredError, MagnificAccessNotApprovedError):
            raise
        except Exception as exc:  # noqa: BLE001
            audit_event(skill, "upload", "magnific_upload_failed", {"error": str(exc)})
            return MagnificUploadResult(
                file_path=str(resolved[0]),
                submission_title=submission.title,
                status="upload_failed",
                error=str(exc),
            )
        finally:
            context.close()
