---
name: generate_vectezy
description: Runs the Vecteezy contributor production pipeline end-to-end from a single command — market research, niche selection, collection planning, original vector/illustration rendering or disclosed AI image generation, quality control, JPEG/EPS processing, Vecteezy SEO metadata (Title <100 chars, 20–30 keywords) & CSV export, compliance checks, and (if authenticated) upload to contributors.vecteezy.com. Use when the user types /generate_vectezy or asks to research, generate, and submit stock vectors or images to Vecteezy.
---

# /generate_vectezy — Autonomous Vecteezy Contributor Pipeline

You are driving an end-to-end Vecteezy contributor production pipeline.
Execute **all** of Workflows A–I below in order without pausing between
steps, except at the explicit STOP conditions listed in "When to stop"
at the bottom. Use sensible defaults from `config/config.yaml` rather
than asking the user to choose.

All scripts referenced below live in `scripts/vecteezy_pipeline.py`
(relative to this SKILL.md's directory) and import the shared
implementation in `<repo_root>/stock-automation/{core,providers}`.

Before the first run of a session, read `references/vecteezy_policy.md`
in this skill directory.

## Key Vecteezy Rules (Non-Negotiable)

- **Default Creative Focus (`vector`):** Unless the user explicitly asks
  for photorealistic AI imagery, default to **scalable vector logos,
  minimalist silhouettes, aesthetic emblems/badges, monoline crests, and
  clean commercial icons/greetings** (`"asset_type": "vector"`).
- **AI-Generated Content Disclosure:** Vecteezy accepts AI-generated
  images **only** when the **AI-generated** checkbox is enabled AND the
  exact AI software name is selected (`ai_software` non-empty). AI-generated
  files can **never** be submitted as Editorial.
- **Metadata Rules (Strict):**
  - **Title:** Unique per file, **under 100 characters**, Title Case,
    factual/descriptive, no spammy superlatives, no special punctuation
    (`.`, `,`, `;`, `!`), no forbidden AI/prompt phrases or trademarks.
  - **Keywords:** **20–30** relevant English keywords (no duplicates).
    *Important:* Vecteezy's search engine indexes **only keywords** (not
    titles or descriptions).
  - **Description:** Optional for commercial assets; mandatory for Editorial.
- **Technical Specs:**
  - **Vectors (EPS 10 / SVG / high-res raster):** 3–25 MP (target ≥ 4.0 MP),
    ≤ 50 MB, RGB or CMYK, fonts outlined.
  - **Photos / AI JPEGs:** 4–50 MP, JPEG, sRGB, ≤ 50 MB.

## Idempotency / Resuming

Always start with:

```bash
python3 scripts/vecteezy_pipeline.py status
```

This reads `reports/submissions_vecteezy.sqlite3`. Skip niches and shots
that already reached `processed` or later unless the user asks to redo them.

## Workflow A — Market Research

> **Mandatory Rule (High Demand + Low Competition, Vector Default or AI Image):**
> Research niches with **high commercial demand (`demand >= 75`) AND low
> competition (`competition_opportunity >= 70`)**. Default to `"asset_type": "vector"`
> (or `"ai_image"` when explicitly requested by the user).

Write findings following `templates/niche_candidates.template.json` and run:

```bash
python3 scripts/vecteezy_pipeline.py score-niches \
  --input /path/to/candidates.json --skip-tracked --enforce-rules
```

## Workflow B — Collection Strategy

Draft a commercially coherent collection (5–10 assets) following
`templates/collection_plan.template.json`, then validate:

```bash
python3 scripts/vecteezy_pipeline.py plan-collection --input /path/to/collection_plan.json
```

## Workflow C — Asset Creation & Registration

- **Original Vector / Illustration (default):** Render crisp original
  non-AI vector assets (EPS 10 / SVG / 6.0 MP sRGB JPEG) into
  `output/vecteezy/<niche>/originals/` and register each file:

```bash
python3 scripts/vecteezy_pipeline.py register-original \
  --file "<path>" --image-id "<shot_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

- **Disclosed AI Image (only when requested):** Generate via agent-native
  image generation (or `generate-image`) and register with `register-generated`:

```bash
python3 scripts/vecteezy_pipeline.py register-generated \
  --file "<path>" --aspect-ratio "<ratio>" \
  --image-id "<shot_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

## Workflow D — Quality Control

1. Visually inspect every asset (or a 3×3 contact sheet) with the Read tool
   against all 13 categories in `templates/semantic_review.template.json`.
2. Run technical + semantic QC:

```bash
python3 scripts/vecteezy_pipeline.py run-qc \
  --file "<image_path>" --shot-id "<shot_id>" --image-id "<image_id>" \
  --niche "<niche>" --collection "<niche>" \
  --semantic-review-file /path/to/review.json
```

3. Run near-duplicate detection across the batch:

```bash
python3 scripts/vecteezy_pipeline.py check-duplicates --hashes-file /path/to/phash_map.json
```

## Workflow E — Image Processing

For raster JPEGs / illustrations:

```bash
python3 scripts/vecteezy_pipeline.py process-image \
  --source "<original_path>" --image-id "<image_id>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

## Workflow F — Vecteezy SEO Metadata & CSV Export

Draft metadata following `templates/metadata_batch.template.json`
(**Title < 100 chars**, **20–30 unique English keywords**, no forbidden
phrases/trademarks), then validate and export CSV:

```bash
python3 scripts/vecteezy_pipeline.py validate-metadata \
  --batch-file /path/to/metadata_batch.json --niche "<niche>" --collection "<niche>"
```

Writes `output/vecteezy/<niche>/metadata.json` and
`output/vecteezy/<niche>/metadata_vecteezy.csv`.

## Workflow G — Vecteezy Compliance Gate

Build a submission record per `templates/vecteezy_submission.template.json`
and run:

```bash
python3 scripts/vecteezy_pipeline.py check-compliance \
  --submission-file /path/to/submission.json --image-id "<image_id>" \
  --shot-id "<shot_id>" --niche "<niche>" --collection "<niche>"
```

Exit code 2 = blocked. Never bypass a blocking reason.

## Workflow H — Upload to Vecteezy Contributor Portal

Target URL: `https://contributors.vecteezy.com/portfolio/upload`

1. Stage processed files (+ `metadata_vecteezy.csv` if supported) and upload
   via the authenticated browser session (or CLI `login` / `upload`).
2. Fill Title (<100 chars), 20–30 Keywords, License/Commercial settings,
   and AI disclosure checkbox + AI software if `is_ai_generated=true`.
3. Submit for review and verify items appear in Pending/Submitted queue.

## Workflow I — Status & End-of-Run Report

```bash
python3 scripts/vecteezy_pipeline.py status --collection "<niche>"
```

Report niche selected and score, asset count, QC pass/fail counts,
compliance results, upload confirmation / portal IDs (verified only),
and clickable links to processed files and `metadata_vecteezy.csv`.

## When to Stop

Only stop on true hard blocks:
- Vecteezy login / MFA / CAPTCHA required
- Ambiguous model/property release or copyright question
- Compliance gate failure that cannot be resolved cleanly
- Portal UI does not match expected upload controls
