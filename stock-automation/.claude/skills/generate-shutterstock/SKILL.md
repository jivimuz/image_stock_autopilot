---
name: generate_shutterstock
description: Runs the Shutterstock contributor production pipeline end-to-end from a single command — market research, niche selection, collection planning, AI concept-preview generation (internal only) or original human-created asset registration, quality control, JPEG/sRGB image processing, Shutterstock SEO metadata & CSV export, strict compliance gate (blocking third-party AI submissions per Shutterstock policy), and (if authenticated) upload to submit.shutterstock.com. Use when the user types /generate_shutterstock or asks to research, prepare, and upload stock photos to Shutterstock.
---

# /generate_shutterstock — Shutterstock-compliant production pipeline

You are driving an end-to-end Shutterstock contributor production
pipeline. Execute **all** of Workflows A–I below in order without
pausing between steps, except at the explicit STOP conditions listed in
"When to stop" at the bottom. Use sensible defaults from
`config/config.yaml` rather than asking the user to choose.

All scripts referenced below live in `scripts/shutterstock_pipeline.py`
(relative to this SKILL.md's directory) and import the shared
implementation in `<repo_root>/stock-automation/{core,providers}`. Run
them with the Bash tool, e.g.:

```bash
python3 scripts/shutterstock_pipeline.py status
```

Before the first run of a session, read
`references/shutterstock_policy.md` in this skill directory — it is the
authoritative, sourced summary of Shutterstock's current contributor
rules that every later step assumes.

## The one rule that overrides everything else

**Third-party AI-generated images can NEVER be uploaded to Shutterstock
in this pipeline.** Shutterstock's Contributor Terms prohibit uploading
AI-generated content created with external tools (Midjourney, DALL-E,
Stable Diffusion, Imagen, Firefly, Flux, etc.) because contributors must
own legal copyright. `core/compliance/shutterstock_rules.py` enforces
this in code, and `providers/marketplace/shutterstock.py`'s
`upload_image()` calls `gate_or_raise()` before opening a browser
(raising `ShutterstockNotEligibleError` / exit code 4).

- AI-generated images may ONLY be created with `role: ai_preview` as
  internal creative-direction / shot-list concept references — never
  submitted to Shutterstock.
- Only genuinely original, human-created photographs or illustrations
  (`role: original_submission`, `is_ai_generated: false`) with verified
  copyright ownership and required releases may proceed to Workflow H
  (upload).
- If the user wants to upload AI-generated stock photos, tell them
  clearly that Shutterstock prohibits external AI submissions and suggest
  `/generate_adobe` (Adobe Stock permits disclosed generative AI).

## Idempotency / resuming

Always start with:

```bash
python3 scripts/shutterstock_pipeline.py status
```

This reads `reports/submissions_shutterstock.sqlite3`. Skip niches and
shots that have already reached `processed` or later unless the user
asks to redo them.

## Workflow A — Market Research

> **Mandatory Rule (High Demand + Low Competition, AI Image or Vector):**
> Always start by searching for niches with **high commercial demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**.
> Researched niches for Shutterstock may target **AI images (`"asset_type": "ai_image"`, restricted to internal `ai_preview` concepting under Shutterstock policy) or vector graphics (`"asset_type": "vector"`)**. Set `"asset_type"` on every candidate.

Use your own WebSearch/WebFetch tools to research commercial buyer
demand on Shutterstock across priority niches (business and remote work,
technology, healthcare and wellness, food and beverage, travel and
tourism, education, family and lifestyle, sustainability, finance,
architecture and interior design, e-commerce and small businesses):

- Trending commercial topics and Shutterstock search demand signals
- Buyer intent and commercial use cases
- Content gaps vs. oversaturated topics
- Seasonal opportunities

Write your findings following `templates/niche_candidates.template.json`
using the five fixed criteria (demand 30%, competition_opportunity 20%,
commercial_usefulness 20%, visual_differentiation 15%,
production_feasibility 15%), then rank and auto-select:

```bash
python3 scripts/shutterstock_pipeline.py score-niches --input /path/to/candidates.json --skip-tracked --enforce-rules
```

This writes `output/shutterstock/niche_ranking.json` and selects the top
niche.

## Workflow B — Collection Strategy

Draft a commercially coherent collection (5–10 shots) following
`templates/collection_plan.template.json`. Each shot needs a distinct
**commercial use case** and a unique composition/angle/subject.

```bash
python3 scripts/shutterstock_pipeline.py plan-collection --input /path/to/collection_plan.json
```

Fix and re-run until it reports `"status": "valid"`.

## Workflow C — Asset Intake (Original Submissions vs. AI Concept Previews)

Shutterstock only accepts original, human-created assets for upload.

### Path A — Registering original human-created assets (eligible for upload)

When the user supplies their own original photographs or illustrations:

1. Validate ownership, commercial rights, releases, and technical
   readiness honestly per `templates/original_asset.template.json`
   (never mark `ownership_confirmed` true without real evidence):

```bash
python3 scripts/shutterstock_pipeline.py validate-original --asset-file /path/to/original_asset.json
```

2. Register each verified original file in the tracker:

```bash
python3 scripts/shutterstock_pipeline.py register-original \
  --file "<path to user's original image>" \
  --image-id "<shot_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

### Path B — Generating AI concept previews (internal shot-list reference ONLY; never uploaded)

If the user wants visual concept mockups/moodboards to plan a real photo
shoot:

- **Agent-native generation (preferred when available, no API key):**
  generate the preview using your native image-generation tool, save
  under `output/shutterstock/<niche>/previews/`, then register it:

```bash
python3 scripts/shutterstock_pipeline.py register-preview \
  --file "<path to preview image>" --aspect-ratio "<ratio>" \
  --image-id "<shot_id>-preview" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

- **External provider via API key (fallback):**

```bash
python3 scripts/shutterstock_pipeline.py generate-preview \
  --prompt "<prompt>" --negative-prompt "<negative_prompt>" \
  --aspect-ratio "<ratio>" --out-dir output/shutterstock/<niche>/previews \
  --image-id "<shot_id>-preview" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

Both preview paths tag the asset as `role=ai_preview` — it will NEVER be
uploaded to Shutterstock.

## Workflow D — Quality Control

For every image (original or preview):

1. **Visually inspect it yourself** with your Read tool against all 13
   categories in `templates/semantic_review.template.json` (anatomy,
   hands/fingers, faces/eyes, object geometry, lighting, perspective,
   shadows, reflections, artifacts, unwanted text, compression
   artifacts, commercial usability, visual originality). Write honest
   notes for every category.
2. Run the combined technical + semantic check:

```bash
python3 scripts/shutterstock_pipeline.py run-qc \
  --file "<image_path>" --shot-id "<shot_id>" \
  --image-id "<image_id>" --niche "<niche>" --collection "<niche>" \
  --semantic-review-file /path/to/your_review.json
```

Exit code 2 = failed. Never upload an image that failed QC.
3. Check for accidental near-duplicates across the collection:

```bash
python3 scripts/shutterstock_pipeline.py check-duplicates --hashes-file /path/to/phash_map.json
```

## Workflow E — Image Processing

For every QC-passed original submission image:

```bash
python3 scripts/shutterstock_pipeline.py process-image \
  --source "<original_image_path>" \
  --image-id "<image_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

Converts to JPEG/sRGB, verifies ≥4.0 MP and ≤50.0 MB (never upscales),
writes to `output/shutterstock/<niche>/processed/`, and leaves the
source untouched.

## Workflow F — SEO Metadata & Bulk CSV Export

Draft Shutterstock metadata following
`templates/metadata_batch.template.json`:

- **Description** (Shutterstock's title field): 5–200 characters,
  natural English descriptive sentence (who/what/where/action). No
  keyword stuffing, no brand/trademark names, no AI-generator phrases.
- **Keywords**: **7–50** relevant keywords (most important first).
- **Categories**: 1 or 2 official Shutterstock categories (put them in
  `extra.categories`, e.g. `["Business/Finance", "People"]`, and the
  primary category in `category`).
- Optional flags in `extra`: `editorial`, `mature_content`,
  `illustration` (booleans; exported as `yes`/`no`).

```bash
python3 scripts/shutterstock_pipeline.py validate-metadata \
  --batch-file /path/to/metadata_batch.json --niche "<niche>" --collection "<niche>"
```

On success this writes `output/shutterstock/<niche>/metadata.json` and
`output/shutterstock/<niche>/metadata_shutterstock.csv` in Shutterstock's
exact UTF-8 bulk-metadata CSV format (`Filename,Description,Keywords,Categories,Editorial,Mature content,Illustration`).

## Workflow G — Shutterstock Compliance Gate

For every image being considered for submission, build a submission
record per `templates/shutterstock_submission.template.json` honestly:

- `role`: `"original_submission"` (or `"ai_preview"` if preview only)
- `is_ai_generated`: set honestly — NEVER set `false` for an AI image
- `provenance_verified` and `has_commercial_rights`: only `true` when
  verified in Workflow C
- `depicts_identifiable_person` / `has_model_release` and
  `depicts_recognizable_property` / `has_property_release`: judge
  honestly; if genuinely ambiguous, **STOP and ask the user**

```bash
python3 scripts/shutterstock_pipeline.py check-compliance \
  --submission-file /path/to/submission.json --image-id "<image_id>" \
  --shot-id "<shot_id>" --niche "<niche>" --collection "<niche>"
```

Exit code 2 = blocked — writes
`output/shutterstock/<niche>/<image_id>_compliance_report.json` with
exact `blocking_reasons`. Never bypass a blocking reason.

## Workflow H — Automatic Upload

Only for images that passed Workflows D, E, F, and G, and only if
`config.yaml: shutterstock.auto_upload` is true:

1. First run (or whenever the session is not authenticated):

```bash
python3 scripts/shutterstock_pipeline.py login
```

Opens a real, visible Chromium window at `submit.shutterstock.com` using
a persistent profile in `.browser_profiles/shutterstock/`. **If not
already logged in, STOP and ask the user to complete login (and any
MFA/CAPTCHA) in that window**, then re-run.

2. Upload each compliant, processed original image:

```bash
python3 scripts/shutterstock_pipeline.py upload \
  --submission-file /path/to/submission.json \
  --file output/shutterstock/<niche>/processed/<file>.jpg \
  --image-id "<image_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

(Add `--model-release <path>` / `--property-release <path>` when
releases are required and on file.)

`upload` calls `gate_or_raise()` internally before opening the browser —
if the submission is AI-generated or non-compliant, it exits with code 4
(`blocked_by_policy`) without touching the browser.

3. **Optional bulk CSV metadata upload** (if the user already uploaded
   assets via web uploader or FTPS and wants to apply
   `metadata_shutterstock.csv` in one step):

```bash
python3 scripts/shutterstock_pipeline.py upload-csv \
  --csv output/shutterstock/<niche>/metadata_shutterstock.csv
```

If the `submit.shutterstock.com` UI does not match expected selectors,
the command returns `upload_failed` — **STOP and report this to the
user**, do not improvise selectors blindly against the live site.

## Workflow I — Submission Tracking

```bash
python3 scripts/shutterstock_pipeline.py status
python3 scripts/shutterstock_pipeline.py status --collection "<niche>"
```

Never report `status: uploaded`, portal asset IDs, approvals, or
earnings unless returned by an actual `upload` command or verified
directly on the portal.

## End-of-run report

Summarize for the user: niche selected and score, collection size,
original assets vs. AI concept previews, QC pass/fail counts, compliance
pass/blocked counts (with exact reasons), upload results
(`uploaded` / `upload_pending_auth` / `blocked_by_policy` /
`upload_failed`), CSV path, and exact resume command if incomplete.

## When to stop

Stop and ask the user, rather than guessing, when you hit:

- User asks to upload AI-generated images to Shutterstock (prohibited by
  Shutterstock policy — explain clearly and offer `/generate_adobe`)
- Missing original human-created files or unverified ownership/rights
- Shutterstock login / MFA / CAPTCHA needed
- Genuinely ambiguous model/property release or editorial situations
- `submit.shutterstock.com` UI not matching expected selectors
- Any policy question not already answered by
  `references/shutterstock_policy.md`
