# Adobe Stock Contributor Policy Reference

Last verified: 2026-12-11. Re-check these pages if more than a few months
have passed, or if Adobe's Contributor Portal UI/behavior doesn't match
what `providers/marketplace/adobe_stock.py` expects.

Primary sources:
- https://helpx.adobe.com/stock/contributor.html
- https://helpx.adobe.com/stock/contributor/submit-your-content/submit-generative-ai-content/generative-ai-content.html
- https://helpx.adobe.com/stock/contributor/submit-your-content/submit-generative-ai-content/adobe-stock-generative-ai-faq.html
- https://helpx.adobe.com/stock/contributor/submit-your-content/submit-photos/technical-legal-requirements-photo-submission.html

## Generative AI content rules

- You must independently confirm your generation tool's license terms
  permit commercial stock submission. Adobe does not vouch for any
  third-party tool's terms.
- Every generative-AI asset must have the **"Created using generative AI
  tools"** checkbox selected on submission. This is required even when
  no release is needed.
- If the content depicts, or could be read as depicting, an identifiable
  real person, a signed **model release** is required — unless you
  instead flag **"People and Property are fictional."**
- Same logic for recognizable real property → **property release** or
  the fictional-property flag.
- Generative AI content **cannot** be submitted as **Illustrative
  Editorial** (that category requires authentic, unmodified real-world
  depictions).
- **Titles must not** include the words "generative AI" or any
  prompt/technical parameters (model names, tool names, etc).
- Excessive submissions of visually similar AI assets are treated as
  **content spam** and can get an account blocked or terminated — this
  is why the collection planner enforces "no two shots with the same
  subject/composition/angle fingerprint."

## Technical requirements (photos)

| Field | Requirement |
|---|---|
| Resolution | 4–100 megapixels |
| File size | ≤ 45 MB |
| Format | JPEG |
| Color profile | sRGB |
| Watermarks/timestamps/branding | Not allowed |
| Keywords | 5–50, most important first (search ranking weighs the first 10) |
| Keyword language | Single language, matching the selected Keyword Language |
| Forbidden in title/keywords | Trademarked names (e.g. "Porsche"), camera specs (e.g. "Nikon", "4K"), content-type words (e.g. "video") on a still photo |

## Upload mechanism

Adobe does not publish a general-access API for third-party contributor
uploads (its public Stock API is buyer/search-facing). Submission is a
manual Contributor Portal flow — automated here via Playwright browser
automation reusing your own authenticated session
(`providers/marketplace/adobe_stock.py`). Login, MFA and any CAPTCHA are
always completed by the human; the automation never attempts to bypass
them.
