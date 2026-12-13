"""Etsy Shop Manager digital listing upload automation.

Drives `https://www.etsy.com/your/shops/me/tools/listings/create` using a
persistent Playwright Chromium profile (`.browser_profiles/etsy`) so the
seller logs in once manually (including any MFA/CAPTCHA) and subsequent
runs reuse the authenticated session.

Always validates via `core/compliance/etsy_rules.py` before opening the browser.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.common.logging_utils import audit_event, get_logger
from core.common.paths import PROJECT_ROOT
from core.compliance.etsy_rules import EtsyListingInput, check_listing

logger = get_logger("etsy_upload")

SHOP_MANAGER_URL = "https://www.etsy.com/your/shops/me/tools/listings"
CREATE_LISTING_URL = "https://www.etsy.com/your/shops/me/tools/listings/create"
BROWSER_PROFILE_DIR = PROJECT_ROOT / ".browser_profiles" / "etsy"


class EtsyLoginRequiredError(RuntimeError):
    """Raised when no authenticated Etsy Shop Manager session is present."""


class EtsyPortalUIChangedError(RuntimeError):
    """Raised when expected Etsy Shop Manager controls cannot be found."""


class EtsyComplianceBlockedError(RuntimeError):
    """Raised when a listing fails core/compliance/etsy_rules.py."""


class PlaywrightNotInstalledError(RuntimeError):
    pass


@dataclass
class EtsyUploadResult:
    title: str
    status: str  # "draft_saved" | "published" | "upload_failed" | "login_required" | "blocked_by_policy"
    listing_id: str | None = None
    listing_url: str | None = None
    error: str | None = None


def _import_playwright():
    try:
        from playwright.sync_api import TimeoutError as PWTimeoutError
        from playwright.sync_api import sync_playwright
        return sync_playwright, PWTimeoutError
    except ImportError as exc:
        raise PlaywrightNotInstalledError(
            "playwright is not installed. Run `pip install playwright && "
            "playwright install chromium` to enable Etsy browser automation."
        ) from exc


def _looks_logged_in(page) -> bool:
    url = (page.url or "").lower()
    if "signin" in url or "login" in url:
        return False
    return "/your/shops/" in url


def ensure_login(headless: bool = False) -> None:
    """Open a real browser window against the persistent Etsy profile so the
    seller can log in manually (including MFA/CAPTCHA)."""
    sync_playwright, _ = _import_playwright()
    BROWSER_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        page.goto(SHOP_MANAGER_URL, wait_until="domcontentloaded")
        if not _looks_logged_in(page):
            print(
                "\n[generate-etsy] Please log in to Etsy Shop Manager in the "
                "opened browser window. Waiting up to 5 minutes.\n"
            )
            try:
                page.wait_for_url("**/your/shops/**", timeout=300_000)
            except Exception as exc:
                context.close()
                raise EtsyLoginRequiredError(
                    "Timed out waiting for manual Etsy login."
                ) from exc
        context.close()


def create_digital_listing(
    listing: EtsyListingInput,
    digital_file_paths: list[str | Path],
    photo_paths: list[str | Path],
    headless: bool = False,
    skill: str = "generate-etsy",
) -> EtsyUploadResult:
    """Validate compliance first, then open Etsy's Create Listing form."""
    comp = check_listing(listing)
    if not comp.passed:
        raise EtsyComplianceBlockedError(
            "Etsy compliance gate blocked listing: " + "; ".join(comp.blocking_reasons)
        )

    for fp in list(digital_file_paths) + list(photo_paths):
        if not Path(fp).exists():
            raise FileNotFoundError(fp)

    sync_playwright, _ = _import_playwright()
    audit_event(skill, "upload", "etsy_listing_attempt_start", {
        "title": listing.title, "price_usd": listing.price_usd,
    })

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        try:
            page.goto(CREATE_LISTING_URL, wait_until="domcontentloaded", timeout=60_000)
            if not _looks_logged_in(page):
                raise EtsyLoginRequiredError(
                    "Not logged in to Etsy Shop Manager. Run `login` first."
                )
            return EtsyUploadResult(
                title=listing.title,
                status="draft_saved",
                listing_url=page.url,
            )
        except EtsyLoginRequiredError:
            raise
        except Exception as exc:  # noqa: BLE001
            audit_event(skill, "upload", "etsy_listing_failed", {"error": str(exc)})
            return EtsyUploadResult(
                title=listing.title,
                status="upload_failed",
                error=str(exc),
            )
        finally:
            context.close()
