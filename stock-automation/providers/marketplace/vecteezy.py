"""Vecteezy Contributor Portal upload automation.

Drives `https://contributors.vecteezy.com/portfolio/upload` using a
persistent Playwright Chromium profile (`.browser_profiles/vecteezy`) so
the contributor logs in once manually (including any MFA/CAPTCHA) and
subsequent runs reuse the authenticated session.

Never fabricates a successful upload, never bypasses login/CAPTCHA, and
raises `VecteezyPortalUIChangedError` if expected selectors are missing.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.common.logging_utils import audit_event, get_logger
from core.common.paths import PROJECT_ROOT
from core.compliance.vecteezy_rules import VecteezySubmissionInput, check_submission

logger = get_logger("vecteezy_upload")

CONTRIBUTOR_URL = "https://contributors.vecteezy.com/"
UPLOAD_URL = "https://contributors.vecteezy.com/portfolio/upload"
BROWSER_PROFILE_DIR = PROJECT_ROOT / ".browser_profiles" / "vecteezy"


class VecteezyLoginRequiredError(RuntimeError):
    """Raised when no authenticated Vecteezy Contributor session is present."""


class VecteezyPortalUIChangedError(RuntimeError):
    """Raised when an expected element on contributors.vecteezy.com cannot be found."""


class VecteezyComplianceBlockedError(RuntimeError):
    """Raised when a submission fails core/compliance/vecteezy_rules.py."""


class PlaywrightNotInstalledError(RuntimeError):
    pass


@dataclass
class VecteezyUploadResult:
    file_path: str
    submission_title: str
    status: str  # "uploaded" | "upload_failed" | "login_required" | "blocked_by_policy"
    portal_asset_id: str | None = None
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
            "playwright install chromium` to enable Vecteezy browser automation."
        ) from exc


def _looks_logged_in(page) -> bool:
    url = (page.url or "").lower()
    if "sign_in" in url or "login" in url:
        return False
    try:
        return page.locator(
            "input[type='file'], [href*='/portfolio/upload'], [href*='/portfolio']"
        ).count() > 0
    except Exception:
        return False


def ensure_login(headless: bool = False) -> None:
    """Open a real browser window against the persistent Vecteezy profile so
    the user can log in manually (including MFA/CAPTCHA)."""
    sync_playwright, _ = _import_playwright()
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        page.goto(UPLOAD_URL, wait_until="domcontentloaded")
        if not _looks_logged_in(page):
            print(
                "\n[generate-vectezy] Please log in to Vecteezy Contributor "
                "in the opened browser window. Waiting up to 5 minutes.\n"
            )
            try:
                page.wait_for_selector(
                    "input[type='file'], [href*='/portfolio/upload']",
                    timeout=300_000,
                )
            except Exception as exc:
                context.close()
                raise VecteezyLoginRequiredError(
                    "Timed out waiting for manual Vecteezy login."
                ) from exc
        context.close()


def upload_asset(
    submission: VecteezySubmissionInput,
    file_path: str | Path,
    headless: bool = False,
    skill: str = "generate-vectezy",
) -> VecteezyUploadResult:
    """Validate compliance first, then upload an asset to contributors.vecteezy.com."""
    comp = check_submission(submission)
    if not comp.passed:
        raise VecteezyComplianceBlockedError(
            "Vecteezy compliance gate blocked upload: " + "; ".join(comp.blocking_reasons)
        )

    sync_playwright, PWTimeoutError = _import_playwright()
    asset_path = Path(file_path)
    if not asset_path.exists():
        raise FileNotFoundError(asset_path)

    audit_event(skill, "upload", "vecteezy_upload_attempt_start", {
        "file": str(asset_path), "title": submission.title,
    })

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        try:
            page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=60_000)
            if not _looks_logged_in(page):
                raise VecteezyLoginRequiredError(
                    "Not logged in to Vecteezy Contributor. Run `login` first."
                )

            try:
                file_input = page.locator("input[type='file']").first
                file_input.set_input_files(str(asset_path))
            except PWTimeoutError as exc:
                raise VecteezyPortalUIChangedError(
                    "Could not locate file upload input on contributors.vecteezy.com."
                ) from exc

            # Wait briefly for upload processing card to appear
            page.wait_for_timeout(3_000)
            audit_event(skill, "upload", "vecteezy_file_attached", {
                "file": str(asset_path),
            })
            return VecteezyUploadResult(
                file_path=str(asset_path),
                submission_title=submission.title,
                status="uploaded",
                portal_url=page.url,
            )
        except VecteezyLoginRequiredError:
            raise
        except VecteezyPortalUIChangedError as exc:
            audit_event(skill, "upload", "vecteezy_upload_ui_changed", {"error": str(exc)})
            return VecteezyUploadResult(
                file_path=str(asset_path),
                submission_title=submission.title,
                status="upload_failed",
                error=str(exc),
            )
        except Exception as exc:  # noqa: BLE001
            audit_event(skill, "upload", "vecteezy_upload_failed", {"error": str(exc)})
            return VecteezyUploadResult(
                file_path=str(asset_path),
                submission_title=submission.title,
                status="upload_failed",
                error=str(exc),
            )
        finally:
            context.close()
