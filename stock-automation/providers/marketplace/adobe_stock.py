"""Adobe Stock Contributor Portal upload automation.

Integration order per spec (Workflow H):
  1. Official contributor submission API — Adobe does not publish a
     general-access API for arbitrary third-party contributor uploads
     (its public Stock API is buyer/search-side only). So this tier is
     not available; we do not invent an endpoint for it.
  2. Supported/authorized integration — none exists for self-serve
     contributors as of the last policy check (see
     core/compliance/adobe_rules.py SOURCE_URLS).
  3. Browser automation using the user's own authenticated session —
     implemented below with Playwright, reusing a persistent browser
     profile so the user logs in once (manually, including any MFA)
     and subsequent runs reuse that session's cookies.

This module never fabricates a successful upload. Every step either
observes a real DOM state change on contributor.stock.adobe.com or
raises/returns a clear failure. If Adobe changes its UI such that a
required selector is not found, `AdobePortalUIChangedError` is raised
and the caller (the SKILL.md workflow) must stop and report it rather
than guessing.
"""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path

from core.common.logging_utils import audit_event, get_logger
from core.common.paths import PROJECT_ROOT

logger = get_logger("adobe_stock_upload")

CONTRIBUTOR_URL = "https://contributor.stock.adobe.com/"
UPLOAD_URL = "https://contributor.stock.adobe.com/en-US/upload"
BROWSER_PROFILE_DIR = PROJECT_ROOT / ".browser_profiles" / "adobe_stock"


class AdobeLoginRequiredError(RuntimeError):
    """Raised when no authenticated Adobe session is present. The caller
    must pause and ask the user to complete login (and any MFA) in the
    browser window this module opens, then re-run."""


class AdobePortalUIChangedError(RuntimeError):
    """Raised when an expected element on the Contributor Portal cannot
    be found, meaning Adobe changed its UI. Never bypassed — the workflow
    must stop safely and report this to the user."""


class PlaywrightNotInstalledError(RuntimeError):
    pass


@dataclass
class AdobeUploadResult:
    file_path: str
    submission_title: str
    status: str  # "uploaded" | "upload_failed" | "login_required"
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
            "playwright install chromium` to enable Adobe Stock browser "
            "automation."
        ) from exc


def ensure_login(headless: bool = False) -> None:
    """Open a real (non-headless) browser against the persistent profile
    and give the user a chance to log in manually. Never attempts to
    fill in credentials, bypass MFA, or script around a CAPTCHA — those
    must always be completed by the human."""
    sync_playwright, _ = _import_playwright()
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        page.goto(CONTRIBUTOR_URL, wait_until="domcontentloaded")
        logged_in = _looks_logged_in(page)
        if not logged_in:
            print(
                "\n[generate-adobe] Please log in to Adobe Stock Contributor "
                "in the opened browser window (complete any MFA prompts). "
                "This window will wait up to 5 minutes.\n"
            )
            try:
                page.wait_for_selector(
                    "[data-automation-id='contributor-nav-profile'], "
                    "[href*='/en-US/upload'], .spectrum-Avatar",
                    timeout=300_000,
                )
            except Exception as exc:
                context.close()
                raise AdobeLoginRequiredError(
                    "Timed out waiting for manual Adobe login. Re-run this "
                    "workflow after logging in."
                ) from exc
        context.close()


def _looks_logged_in(page) -> bool:
    try:
        return page.locator(
            "[data-automation-id='contributor-nav-profile'], .spectrum-Avatar"
        ).count() > 0
    except Exception:
        return False


def upload_image(
    processed_image_path: str | Path,
    title: str,
    keywords: list[str],
    category: str,
    ai_disclosure_required: bool,
    people_fictional: bool,
    property_fictional: bool,
    model_release_path: str | Path | None = None,
    property_release_path: str | Path | None = None,
    headless: bool = False,
    skill: str = "generate-adobe",
) -> AdobeUploadResult:
    """Drives the real Contributor Portal upload flow. Requires an
    existing authenticated session (run `ensure_login()` first)."""
    sync_playwright, PWTimeoutError = _import_playwright()
    processed_image_path = Path(processed_image_path)
    if not processed_image_path.exists():
        raise FileNotFoundError(processed_image_path)

    audit_event(skill, "upload", "adobe_upload_attempt_start", {
        "file": str(processed_image_path), "title": title,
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
                raise AdobeLoginRequiredError(
                    "Not logged in to Adobe Stock Contributor. Run "
                    "ensure_login() first and complete login manually."
                )

            try:
                file_input = page.locator("input[type='file']").first
                file_input.set_input_files(str(processed_image_path))
            except PWTimeoutError as exc:
                raise AdobePortalUIChangedError(
                    "Could not find the file upload input on the "
                    "Contributor Portal — the UI may have changed."
                ) from exc

            # Wait for the asset to appear processed in the review list
            # before touching metadata fields.
            try:
                page.wait_for_selector(
                    "[data-automation-id='asset-thumbnail'], .asset-card, "
                    "[data-testid='asset-row']",
                    timeout=120_000,
                )
            except PWTimeoutError as exc:
                raise AdobePortalUIChangedError(
                    "Uploaded asset never appeared in the review list — "
                    "the Contributor Portal UI may have changed, or the "
                    "upload failed."
                ) from exc

            asset_row = page.locator(
                "[data-automation-id='asset-thumbnail'], .asset-card, "
                "[data-testid='asset-row']"
            ).first
            asset_row.click()

            _fill_field(page, ["[data-automation-id='title-input']", "textarea[name='title']"], title)
            _fill_field(
                page,
                ["[data-automation-id='keywords-input']", "input[name='keywords']"],
                ", ".join(keywords),
            )
            _select_option(page, ["[data-automation-id='category-select']", "select[name='category']"], category)

            if ai_disclosure_required:
                _check_box(
                    page,
                    ["[data-automation-id='generative-ai-checkbox']", "input[name='generativeAi']"],
                )
            if people_fictional:
                _check_box(page, ["[data-automation-id='people-fictional-checkbox']"])
            if property_fictional:
                _check_box(page, ["[data-automation-id='property-fictional-checkbox']"])
            if model_release_path:
                _upload_release(page, "[data-automation-id='model-release-upload']", model_release_path)
            if property_release_path:
                _upload_release(page, "[data-automation-id='property-release-upload']", property_release_path)

            save_btn = page.locator(
                "button:has-text('Submit'), button:has-text('Save'), "
                "[data-automation-id='submit-button']"
            ).first
            save_btn.click()

            page.wait_for_selector(
                "[data-automation-id='submission-confirmed'], text=Submitted",
                timeout=60_000,
            )

            asset_id = asset_row.get_attribute("data-asset-id") or ""
            result = AdobeUploadResult(
                file_path=str(processed_image_path),
                submission_title=title,
                status="uploaded",
                portal_asset_id=asset_id or None,
                portal_url=f"{CONTRIBUTOR_URL}en-US/contributor/content/{asset_id}" if asset_id else None,
            )
            audit_event(skill, "upload", "adobe_upload_succeeded", {
                "file": str(processed_image_path), "asset_id": asset_id,
            })
            return result

        except AdobeLoginRequiredError:
            raise
        except AdobePortalUIChangedError as exc:
            audit_event(skill, "upload", "adobe_upload_ui_changed", {"error": str(exc)})
            return AdobeUploadResult(
                file_path=str(processed_image_path), submission_title=title,
                status="upload_failed", error=str(exc),
            )
        except Exception as exc:  # noqa: BLE001
            audit_event(skill, "upload", "adobe_upload_failed", {"error": str(exc)})
            return AdobeUploadResult(
                file_path=str(processed_image_path), submission_title=title,
                status="upload_failed", error=str(exc),
            )
        finally:
            context.close()


def _fill_field(page, selectors: list[str], value: str) -> None:
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() > 0:
            loc.first.fill(value)
            return
    raise AdobePortalUIChangedError(f"Could not find input for selectors {selectors}")


def _select_option(page, selectors: list[str], value: str) -> None:
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() > 0:
            try:
                loc.first.select_option(label=value)
            except Exception:
                loc.first.click()
                page.locator(f"text={value}").first.click()
            return
    raise AdobePortalUIChangedError(f"Could not find category selector for {selectors}")


def _check_box(page, selectors: list[str]) -> None:
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() > 0 and not loc.first.is_checked():
            loc.first.check()
            return
    raise AdobePortalUIChangedError(f"Could not find checkbox for selectors {selectors}")


def _upload_release(page, selector: str, release_path: str | Path) -> None:
    loc = page.locator(selector)
    if loc.count() == 0:
        raise AdobePortalUIChangedError(f"Could not find release upload input '{selector}'")
    loc.first.set_input_files(str(release_path))
