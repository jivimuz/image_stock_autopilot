---
name: generate_etsy
description: Runs the Etsy Digital Downloads production pipeline end-to-end from a single command — market research, niche selection, digital bundle planning, original vector/SVG/EPS/PNG bundle creation + mockup rendering, quality control, ZIP packaging (<=20MB, <=70-char filenames), Etsy SEO metadata (Title <=140 chars, 13 tags <=20 chars) & CSV export, Etsy Creativity Standards & AI disclosure compliance gate, and (if authenticated) listing creation on etsy.com/your/shops/me/tools/listings/create. Use when the user types /generate_etsy or asks to research, create, package, and list digital download products on Etsy.
---

# /generate_etsy — Autonomous Etsy Digital Downloads Pipeline

You are driving an end-to-end Etsy Digital Downloads production pipeline.
Execute **all** of Workflows A–I below in order without pausing between
steps, except at the explicit STOP conditions listed in "When to stop".

All scripts live in `scripts/etsy_pipeline.py` (relative to this SKILL.md)
and import shared modules in `<repo_root>/stock-automation/{core,providers}`.

Before the first run of a session, read `references/etsy_policy.md`.

## Key Etsy Digital Download Rules (Non-Negotiable)

- **Default Creative Focus (`vector` digital bundles):** Unless the user
  explicitly requests another product type, build high-converting
  **instant-download vector bundles** (SVG + EPS 10 + high-res transparent
  PNG + README license packed in a clean `.zip` archive) such as minimalist
  logo/emblem kits, eco-friendly product badges, Cricut/Silhouette cut-file
  sets, or printable greeting/wall-art sets (`"asset_type": "vector"`).
- **Budget-Friendly Pricing:** Target **under $5** (`$2.99–$4.99`, default
  `$3.99`) per digital listing for fast buyer conversion.
- **Strict File Limits:**
  - Up to **5 downloadable files** per listing, **≤ 20 MB** each.
  - Filenames **≤ 70 characters**, using only `A-Z`, `0-9`, `.`, `_`, `-`.
  - Standalone `.svg`/`.eps`/`.ttf`/`.otf` are NOT accepted directly by Etsy
    — **always package vectors inside a `.zip` file**.
- **Strict SEO Metadata:**
  - **Title:** Front-load primary buyer keywords, **≤ 140 characters**,
    readable, no trademarks.
  - **Tags:** Exactly **13 multi-word tags** (max 13), each **≤ 20 characters**,
    zero duplicates.
- **Listing Photos / Mockups:** Create clean listing preview images
  (2000–3000px sRGB JPEG/PNG) accurately showing the actual bundle contents
  buyers will receive (hero cover + full grid overview + format callouts).
- **AI Disclosure & Creativity Standards:**
  - Original human-created vector/digital bundles need no AI disclosure.
  - If AI was used (`is_ai_generated=true`), **explicit AI disclosure in
    the listing description is mandatory**.
  - AI prompt bundles and AI-written functional guides/patterns are strictly
    prohibited and blocked by `core/compliance/etsy_rules.py`.

## Idempotency / Resuming

```bash
python3 scripts/etsy_pipeline.py status
```

## Workflow A — Market Research

Research Etsy digital download niches with **high buyer demand (`demand >= 75`)
AND low competition (`competition_opportunity >= 70`)**. Default to
`"asset_type": "vector"`.

```bash
python3 scripts/etsy_pipeline.py score-niches \
  --input /path/to/candidates.json --skip-tracked --enforce-rules
```

## Workflow B — Bundle & Collection Strategy

Plan a coherent digital bundle (e.g., 6–12 cohesive designs + listing mockups)
following `templates/collection_plan.template.json`:

```bash
python3 scripts/etsy_pipeline.py plan-collection --input /path/to/collection_plan.json
```

## Workflow C — Asset Creation, Mockups & ZIP Packaging

1. Render original vector assets (EPS 10 + SVG + transparent PNG) and clean
   listing preview mockups into `output/etsy/<niche>/`.
2. Package the downloadable bundle into a `.zip` file (`≤ 20 MB`, filename
   `≤ 70` chars using only `A-Z`, `0-9`, `.`, `_`, `-`).
3. Register each asset:

```bash
python3 scripts/etsy_pipeline.py register-original \
  --file "<zip_or_preview_path>" --image-id "<shot_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

## Workflow D — Quality Control

1. Visually inspect the bundle preview grid & listing mockup(s) with Read.
2. Run technical + semantic QC on listing preview images:

```bash
python3 scripts/etsy_pipeline.py run-qc \
  --file "<preview_jpg>" --shot-id "<shot_id>" --image-id "<image_id>" \
  --niche "<niche>" --collection "<niche>" \
  --semantic-review-file /path/to/review.json
```

## Workflow E — Preview Image Processing

```bash
python3 scripts/etsy_pipeline.py process-image \
  --source "<preview_path>" --image-id "<image_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

## Workflow F — Etsy SEO Metadata & CSV Export

Draft metadata per `templates/metadata_batch.template.json` (**Title ≤ 140 chars**,
**13 tags ≤ 20 chars each**, **Price `$2.99–$4.99`**, clear description with
what's included and commercial/personal usage terms):

```bash
python3 scripts/etsy_pipeline.py validate-metadata \
  --batch-file /path/to/metadata_batch.json --niche "<niche>" --collection "<niche>"
```

Writes `output/etsy/<niche>/metadata.json` and `output/etsy/<niche>/metadata_etsy.csv`.

## Workflow G — Etsy Compliance Gate

Build a listing record per `templates/etsy_listing.template.json` and run:

```bash
python3 scripts/etsy_pipeline.py check-compliance \
  --listing-file /path/to/listing.json --image-id "<listing_id>" \
  --shot-id "<listing_id>" --niche "<niche>" --collection "<niche>"
```

Exit code 2 = blocked. Never bypass a blocking reason.

## Workflow H — Create Digital Listing on Etsy Shop Manager

Target URL: `https://www.etsy.com/your/shops/me/tools/listings/create`

1. Stage the `.zip` digital download file(s) and listing mockup photo(s).
2. Fill Title, Description, **Digital** type, attach `.zip` digital file(s),
   upload listing mockup photos, set Price (`$2.99–$4.99`), Category, and all
   13 Tags.
3. Save as **Draft** (or **Publish** when authorized; note Etsy charges a
   `$0.20` listing fee on publish — pause if payment/billing confirmation is
   required).

## Workflow I — Status & End-of-Run Report

```bash
python3 scripts/etsy_pipeline.py status --collection "<niche>"
```

Summarize niche & score, bundle contents, ZIP size, QC & compliance results,
listing status/URL (verified only), and clickable links to the `.zip` bundle,
mockups, and `metadata_etsy.csv`.

## When to Stop

Only stop on true hard blocks:
- Etsy login / MFA / CAPTCHA required
- Billing / listing fee (`$0.20`) payment confirmation prompt
- Compliance gate failure (e.g., tag >20 chars, file >20 MB, missing AI disclosure)
- Etsy Shop Manager UI does not match expected form controls
