"""Envato submission integration.

Unlike Adobe Stock, Envato has no public API for authors to submit new
items — its public REST API (api.envato.com) is buyer/catalog-facing
only (search, license lookups, account stats for existing sales). Item
submission has always been a manual web-form flow on author.envato.com.

More importantly: as encoded in core/compliance/envato_rules.py, the
current, officially documented Envato policy means an AI-generated
stock image can never be the actual downloadable product here (author
applications paused + stock photography excluded from reopening + AI
content banned from downloadable files). So this module's upload path
is intentionally gated shut for that content type, and will refuse to
run unless core.compliance.envato_rules.check_eligibility says the
specific asset is eligible (role=ORIGINAL_DOWNLOADABLE, real author
account, open category, all releases/rights present).

If the user has an eligible original asset and an approved author
account in an open category, `upload_original_asset` drives the real
author.envato.com submission form via Playwright, the same way the
Adobe module drives Adobe's.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from core.common.logging_utils import audit_event, get_logger
from core.common.paths import PROJECT_ROOT
from core.compliance.envato_rules import AssetSubmissionInput, EligibilityResult, check_eligibility

logger = get_logger("envato_upload")

AUTHOR_SUBMIT_URL = "https://author.envato.com/submit"
BROWSER_PROFILE_DIR = PROJECT_ROOT / ".browser_profiles" / "envato"


class EnvatoNotEligibleError(RuntimeError):
    """Raised when check_eligibility() blocked the submission. Always
    caught by the caller and turned into a compliance report — never
    silently swallowed, never retried through another route."""


class EnvatoPortalUIChangedError(RuntimeError):
    pass


class PlaywrightNotInstalledError(RuntimeError):
    pass


@dataclass
class EnvatoUploadResult:
    file_path: str
    item_title: str
    status: str  # "uploaded" | "upload_failed" | "blocked_by_policy" | "login_required"
    item_id: str | None = None
    item_url: str | None = None
    error: str | None = None


def _import_playwright():
    try:
        from playwright.sync_api import TimeoutError as PWTimeoutError
        from playwright.sync_api import sync_playwright
        return sync_playwright, PWTimeoutError
    except ImportError as exc:
        raise PlaywrightNotInstalledError(
            "playwright is not installed. Run `pip install playwright && "
            "playwright install chromium` to enable Envato browser automation."
        ) from exc


def gate_or_raise(sub: AssetSubmissionInput) -> EligibilityResult:
    """Always call this before even considering an upload. Returns the
    EligibilityResult (for the compliance report) and raises
    EnvatoNotEligibleError if the asset is not eligible, so a caller
    can never accidentally fall through to the upload code below."""
    result = check_eligibility(sub)
    audit_event("generate-envato", "eligibility", "eligibility_checked", {
        "category": sub.category,
        "role": sub.role.value,
        "is_ai_generated": sub.is_ai_generated,
        "eligible": result.eligible_for_submission,
        "reasons": result.blocking_reasons,
    })
    if not result.eligible_for_submission:
        raise EnvatoNotEligibleError(
            "Envato submission blocked by eligibility gate:\n"
            + "\n".join(f"- {r}" for r in result.blocking_reasons)
        )
    return result


def upload_original_asset(
    sub: AssetSubmissionInput,
    file_path: str | Path,
    title: str,
    description: str,
    tags: list[str],
    headless: bool = False,
) -> EnvatoUploadResult:
    """Only reachable path to an actual Envato submission. Will raise
    EnvatoNotEligibleError before touching the browser if the asset is
    not eligible — this is intentional and must not be worked around."""
    gate_or_raise(sub)  # raises if ineligible; never bypassed

    sync_playwright, PWTimeoutError = _import_playwright()
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(file_path)

    audit_event("generate-envato", "upload", "envato_upload_attempt_start", {
        "file": str(file_path), "title": title,
    })

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            str(BROWSER_PROFILE_DIR), headless=headless
        )
        page = context.new_page()
        try:
            page.goto(AUTHOR_SUBMIT_URL, wait_until="domcontentloaded", timeout=60_000)

            if "login" in page.url or page.locator("input[name='username']").count() > 0:
                context.close()
                return EnvatoUploadResult(
                    file_path=str(file_path), item_title=title, status="login_required",
                    error="Not logged in to author.envato.com. Log in manually in a "
                          "browser using this profile directory, then re-run.",
                )

            try:
                file_input = page.locator("input[type='file']").first
                file_input.set_input_files(str(file_path))
            except PWTimeoutError as exc:
                raise EnvatoPortalUIChangedError(
                    "Could not find the file upload input on author.envato.com — "
                    "the UI may have changed."
                ) from exc

            _fill_if_present(page, ["input[name='title']", "[data-testid='item-title']"], title)
            _fill_if_present(page, ["textarea[name='description']"], description)
            _fill_if_present(page, ["input[name='tags']"], ", ".join(tags))

            submit = page.locator("button:has-text('Submit')").first
            if submit.count() == 0:
                raise EnvatoPortalUIChangedError("Could not find the submit button on author.envato.com")
            submit.click()

            page.wait_for_selector("text=Submitted, text=Pending review", timeout=60_000)

            result = EnvatoUploadResult(
                file_path=str(file_path), item_title=title, status="uploaded",
            )
            audit_event("generate-envato", "upload", "envato_upload_succeeded", {"file": str(file_path)})
            return result
        except EnvatoPortalUIChangedError as exc:
            audit_event("generate-envato", "upload", "envato_upload_ui_changed", {"error": str(exc)})
            return EnvatoUploadResult(file_path=str(file_path), item_title=title, status="upload_failed", error=str(exc))
        except Exception as exc:  # noqa: BLE001
            audit_event("generate-envato", "upload", "envato_upload_failed", {"error": str(exc)})
            return EnvatoUploadResult(file_path=str(file_path), item_title=title, status="upload_failed", error=str(exc))
        finally:
            context.close()


def _fill_if_present(page, selectors: list[str], value: str) -> None:
    for sel in selectors:
        loc = page.locator(sel)
        if loc.count() > 0:
            loc.first.fill(value)
            return
