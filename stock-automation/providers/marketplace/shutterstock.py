"""Shutterstock Contributor Portal upload automation.

Integration order:
  1. Official contributor submission API — Shutterstock's public REST API
     (api.shutterstock.com) is buyer/licensing/search-side only; it does
     not expose a self-serve contributor upload endpoint.
  2. Browser automation against submit.shutterstock.com using the user's
     own authenticated session (Playwright + persistent browser profile).
     Also supports uploading a prepared Shutterstock bulk-metadata CSV
     via the portal's CSV button after assets are uploaded.

Hard compliance gate (defense in depth):
  As encoded in core/compliance/shutterstock_rules.py, Shutterstock
  prohibits contributors from submitting third-party AI-generated
  content. `upload_image()` ALWAYS calls `gate_or_raise(sub)` before
  touching Playwright, raising `ShutterstockNotEligibleError` if the
  submission is AI-generated or fails any mandatory compliance check.

This module never fabricates a successful upload, never fills in
credentials, and never attempts to bypass MFA or CAPTCHA.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.common.logging_utils import audit_event, get_logger
from core.common.paths import PROJECT_ROOT
from core.compliance.shutterstock_rules import (
    ShutterstockComplianceResult,
    ShutterstockSubmissionInput,
    check_submission,
)

logger = get_logger("shutterstock_upload")

CONTRIBUTOR_URL = "https://submit.shutterstock.com/"
UPLOAD_URL = "https://submit.shutterstock.com/upload"
NOT_SUBMITTED_URL = "https://submit.shutterstock.com/portfolio/not_submitted"
BROWSER_PROFILE_DIR = PROJECT_ROOT / ".browser_profiles" / "shutterstock"


class ShutterstockNotEligibleError(RuntimeError):
    """Raised when check_submission() blocks the asset (e.g. AI-generated
    content, missing provenance, missing release, invalid metadata/specs).
    Never silently swallowed or bypassed."""


class ShutterstockLoginRequiredError(RuntimeError):
    """Raised when no authenticated Shutterstock Contributor session is
    present. Caller must pause and ask the user to log in manually."""


class ShutterstockPortalUIChangedError(RuntimeError):
    """Raised when an expected element on submit.shutterstock.com cannot
    be found. Caller must stop safely and report this to the user."""


class PlaywrightNotInstalledError(RuntimeError):
    pass


@dataclass
class ShutterstockUploadResult:
    file_path: str
    submission_description: str
    status: str  # "uploaded" | "upload_failed" | "blocked_by_policy" | "login_required"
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
            "playwright install chromium` to enable Shutterstock browser "
            "automation."
        ) from exc


def gate_or_raise(sub: ShutterstockSubmissionInput) -> ShutterstockComplianceResult:
    """Mandatory compliance gate called before any upload attempt.
    Raises ShutterstockNotEligibleError if the asset is blocked."""
    result = check_submission(sub)
    audit_event("generate-shutterstock", "compliance", "compliance_gate_checked", {
        "role": sub.role.value,
        "is_ai_generated": sub.is_ai_generated,
        "eligible": result.eligible_for_submission,
        "reasons": result.blocking_reasons,
    })
    if not result.eligible_for_submission:
        reasons = result.blocking_reasons or [result.allowed_use or "Asset is not eligible for submission."]
        raise ShutterstockNotEligibleError(
            "Shutterstock submission blocked by compliance gate:\n"
            + "\n".join(f"- {r}" for r in reasons)
        )
    return result


def _looks_logged_in(page) -> bool:
    url = (page.url or "").lower()
    if "login" in url or "signin" in url or "accounts.shutterstock.com" in url:
        return False
    try:
        return page.locator(
            "[data-testid='user-menu'], [data-automation='account-menu'], "
            "a[href*='/upload'], a[href*='/portfolio']"
        ).count() > 0
    except Exception:
        return False


def ensure_login(headless: bool = False) -> None:
    """Open a real (non-headless) Chromium window against the persistent
    profile so the user can log in to submit.shutterstock.com manually
    (including any MFA or CAPTCHA). Never fills credentials."""
    sync_playwright, _ = _import_playwright()
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        page.goto(CONTRIBUTOR_URL, wait_until="domcontentloaded")
        if not _looks_logged_in(page):
            print(
                "\n[generate-shutterstock] Please log in to Shutterstock Contributor "
                "(submit.shutterstock.com) in the opened browser window (complete any "
                "MFA/CAPTCHA prompts). This window will wait up to 5 minutes.\n"
            )
            try:
                page.wait_for_selector(
                    "[data-testid='user-menu'], [data-automation='account-menu'], "
                    "a[href*='/upload'], a[href*='/portfolio']",
                    timeout=300_000,
                )
            except Exception as exc:
                context.close()
                raise ShutterstockLoginRequiredError(
                    "Timed out waiting for manual Shutterstock login. Re-run "
                    "after logging in."
                ) from exc
        context.close()


def upload_image(
    sub: ShutterstockSubmissionInput,
    processed_image_path: str | Path,
    model_release_path: str | Path | None = None,
    property_release_path: str | Path | None = None,
    headless: bool = False,
    skill: str = "generate-shutterstock",
) -> ShutterstockUploadResult:
    """Upload a compliant, original, human-created image to
    submit.shutterstock.com. Always calls gate_or_raise(sub) first."""
    gate_or_raise(sub)  # hard stop — never bypassed

    sync_playwright, PWTimeoutError = _import_playwright()
    processed_image_path = Path(processed_image_path)
    if not processed_image_path.exists():
        raise FileNotFoundError(processed_image_path)

    audit_event(skill, "upload", "shutterstock_upload_attempt_start", {
        "file": str(processed_image_path),
        "description": sub.description,
    })

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        try:
            page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=60_000)

            if not _looks_logged_in(page):
                context.close()
                raise ShutterstockLoginRequiredError(
                    "Not logged in to submit.shutterstock.com. Run `login` "
                    "first and complete login manually."
                )

            try:
                file_input = page.locator("input[type='file']").first
                file_input.set_input_files(str(processed_image_path))
            except PWTimeoutError as exc:
                raise ShutterstockPortalUIChangedError(
                    "Could not find the file upload input on submit.shutterstock.com "
                    "— the UI may have changed."
                ) from exc

            # Wait for upload completion / Next button, then move to To Submit view
            try:
                next_btn = page.locator(
                    "button:has-text('Next'), button:has-text('Add details'), "
                    "a[href*='not_submitted']"
                ).first
                next_btn.wait_for(state="visible", timeout=120_000)
                next_btn.click()
            except PWTimeoutError:
                page.goto(NOT_SUBMITTED_URL, wait_until="domcontentloaded", timeout=60_000)

            # Select the newly uploaded asset card
            try:
                asset_card = page.locator(
                    "[data-testid='media-card'], [data-automation='media-item'], "
                    ".media-card, [data-asset-id]"
                ).first
                asset_card.wait_for(state="visible", timeout=120_000)
                asset_card.click()
            except PWTimeoutError as exc:
                raise ShutterstockPortalUIChangedError(
                    "Uploaded asset never appeared in Shutterstock's Unsubmitted "
                    "queue — the UI may have changed or the upload failed."
                ) from exc

            _fill_field(
                page,
                [
                    "textarea[name='description']",
                    "[data-testid='description-input']",
                    "textarea[placeholder*='description' i]",
                ],
                sub.description,
            )
            _fill_field(
                page,
                [
                    "input[name='keywords']",
                    "textarea[name='keywords']",
                    "[data-testid='keywords-input']",
                ],
                ", ".join(sub.keywords),
            )

            if sub.categories:
                _select_option(
                    page,
                    [
                        "select[name='category1']",
                        "[data-testid='category-1']",
                        "select[name='categories']",
                    ],
                    sub.categories[0],
                )
            if len(sub.categories) > 1:
                _select_option(
                    page,
                    ["select[name='category2']", "[data-testid='category-2']"],
                    sub.categories[1],
                    required=False,
                )

            if sub.is_editorial:
                _check_box(page, ["input[name='editorial']", "[data-testid='editorial-checkbox']"])
            if sub.is_illustration:
                _check_box(page, ["input[name='illustration']", "[data-testid='illustration-checkbox']"])
            if sub.is_mature_content:
                _check_box(page, ["input[name='mature']", "[data-testid='mature-checkbox']"])

            if model_release_path:
                _upload_release(page, "input[data-testid='model-release-upload'], input[name='model_release']", model_release_path)
            if property_release_path:
                _upload_release(page, "input[data-testid='property-release-upload'], input[name='property_release']", property_release_path)

            submit_btn = page.locator(
                "button:has-text('Submit'), [data-testid='submit-button']"
            ).first
            if submit_btn.count() == 0:
                raise ShutterstockPortalUIChangedError(
                    "Could not find the Submit button on submit.shutterstock.com."
                )
            submit_btn.click()

            page.wait_for_selector(
                "text=Submitted, text=Pending review, [data-testid='submission-confirmed']",
                timeout=60_000,
            )

            asset_id = asset_card.get_attribute("data-asset-id") or ""
            result = ShutterstockUploadResult(
                file_path=str(processed_image_path),
                submission_description=sub.description,
                status="uploaded",
                portal_asset_id=asset_id or None,
                portal_url=f"{CONTRIBUTOR_URL}portfolio/pending" if asset_id else None,
            )
            audit_event(skill, "upload", "shutterstock_upload_succeeded", {
                "file": str(processed_image_path),
                "asset_id": asset_id,
            })
            return result

        except ShutterstockLoginRequiredError:
            raise
        except ShutterstockPortalUIChangedError as exc:
            audit_event(skill, "upload", "shutterstock_upload_ui_changed", {"error": str(exc)})
            return ShutterstockUploadResult(
                file_path=str(processed_image_path),
                submission_description=sub.description,
                status="upload_failed",
                error=str(exc),
            )
        except Exception as exc:  # noqa: BLE001
            audit_event(skill, "upload", "shutterstock_upload_failed", {"error": str(exc)})
            return ShutterstockUploadResult(
                file_path=str(processed_image_path),
                submission_description=sub.description,
                status="upload_failed",
                error=str(exc),
            )
        finally:
            context.close()


def upload_csv_metadata(
    csv_path: str | Path,
    headless: bool = False,
    skill: str = "generate-shutterstock",
) -> dict:
    """Upload a prepared Shutterstock bulk-metadata CSV via the CSV button
    on submit.shutterstock.com/portfolio/not_submitted. Assets must already
    be uploaded and visible under Unsubmitted."""
    sync_playwright, PWTimeoutError = _import_playwright()
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(csv_path)

    audit_event(skill, "upload", "shutterstock_csv_upload_start", {"csv": str(csv_path)})

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        try:
            page.goto(NOT_SUBMITTED_URL, wait_until="domcontentloaded", timeout=60_000)
            if not _looks_logged_in(page):
                context.close()
                raise ShutterstockLoginRequiredError(
                    "Not logged in to submit.shutterstock.com. Run `login` first."
                )

            csv_btn = page.locator("button:has-text('CSV'), [data-testid='csv-upload-button']").first
            if csv_btn.count() == 0:
                raise ShutterstockPortalUIChangedError(
                    "Could not find the CSV metadata upload button on "
                    "submit.shutterstock.com/portfolio/not_submitted."
                )
            csv_btn.click()

            try:
                csv_input = page.locator("input[type='file'][accept*='csv' i], input[type='file']").first
                csv_input.set_input_files(str(csv_path))
            except PWTimeoutError as exc:
                raise ShutterstockPortalUIChangedError(
                    "Could not find the CSV file input after clicking the CSV button."
                ) from exc

            page.wait_for_selector("text=uploaded, text=processed, text=matched", timeout=60_000)
            audit_event(skill, "upload", "shutterstock_csv_upload_succeeded", {"csv": str(csv_path)})
            return {"status": "csv_uploaded", "csv": str(csv_path)}
        finally:
            context.close()


def _fill_field(page, selectors: list[str], value: str) -> None:
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() > 0:
            loc.first.fill(value)
            return
    raise ShutterstockPortalUIChangedError(f"Could not find input for selectors {selectors}")


def _select_option(page, selectors: list[str], value: str, required: bool = True) -> None:
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() > 0:
            try:
                loc.first.select_option(label=value)
            except Exception:
                loc.first.click()
                page.locator(f"text={value}").first.click()
            return
    if required:
        raise ShutterstockPortalUIChangedError(f"Could not find category selector for {selectors}")


def _check_box(page, selectors: list[str]) -> None:
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() > 0 and not loc.first.is_checked():
            loc.first.check()
            return
    raise ShutterstockPortalUIChangedError(f"Could not find checkbox for selectors {selectors}")


def _upload_release(page, selector: str, release_path: str | Path) -> None:
    loc = page.locator(selector)
    if loc.count() == 0:
        raise ShutterstockPortalUIChangedError(f"Could not find release upload input '{selector}'")
    loc.first.set_input_files(str(release_path))
