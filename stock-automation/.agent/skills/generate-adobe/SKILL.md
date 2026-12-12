---
name: generate_adobe
description: Runs the complete Adobe Stock AI image production pipeline end-to-end from a single command — market research, niche selection, collection planning, image generation, quality control, metadata, compliance checks, and (if authenticated) upload to the Adobe Stock Contributor Portal. Use when the user types /generate_adobe or asks to research, generate, and submit a stock photo collection to Adobe Stock.
---

# /generate_adobe — Adobe Stock autonomous production pipeline

You are driving an end-to-end stock-photography production pipeline for
Adobe Stock. Execute **all** of Workflows A–I below in order, without
pausing for confirmation between steps, except at the explicit STOP
conditions listed in "When to stop" at the bottom. Use sensible defaults
from `config/config.yaml` rather than asking the user to choose.

All scripts referenced below live in `scripts/adobe_pipeline.py`
(relative to this SKILL.md's directory) and import the shared
implementation in `<repo_root>/stock-automation/{core,providers}`. Run
them with the Bash tool, e.g.:

```bash
python3 scripts/adobe_pipeline.py status
```

Project root discovery is automatic (`core/common/paths.py` walks up
from the script). Run commands from anywhere inside the repo.

Before the first run of a session, read `references/adobe_stock_policy.md`
in this skill directory — it is the authoritative, sourced summary of
Adobe's current contributor rules that every later step assumes.

## Idempotency / resuming

Always start with:

```bash
python3 scripts/adobe_pipeline.py status
```

This reads `reports/submissions_adobe.sqlite3`. If a niche/collection
already has rows that aren't `uploaded`/`approved`/`rejected`, resume it
(`score-niches --skip-tracked` will not re-pick a niche that's already
fully produced; for partially-produced collections, regenerate only the
shots whose tracked status is before where the interruption happened —
never regenerate a shot that already reached `processed` or later).

## Workflow A — Market Research

> **Mandatory Rule (High Demand + Low Competition, AI Image or Vector):**
> Always start by searching for niches with **high commercial demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**.
> Planned assets for Adobe Stock may be **AI images (`"asset_type": "ai_image"`) or vector graphics (`"asset_type": "vector"`)**. Set `"asset_type"` on every candidate.

Use your own WebSearch/WebFetch tools (not a script) to research, for
several candidate niches drawn from the spec's priority list (business
and remote work, technology/AI, healthcare and wellness, food and
beverage, travel and tourism, education, family and lifestyle,
sustainability, finance, architecture and interior design, e-commerce
and small businesses):

- Trending commercial topics and search demand signals
- Buyer intent and realistic commercial use cases
- Content gaps vs. oversaturated/competitive topics
- Seasonal opportunities and emerging trends

Do not assume a trending topic is automatically profitable — look for
evidence of actual buyer demand and check how saturated Adobe Stock's
existing results look for the term.

Write your findings into a candidates file following
`templates/niche_candidates.template.json`, scoring each niche 0-100 on
the five fixed criteria (demand 30%, competition_opportunity 20%,
commercial_usefulness 20%, visual_differentiation 15%, production_feasibility
15%) with one sentence of evidence per score. Then rank and auto-select:

```bash
python3 scripts/adobe_pipeline.py score-niches --input /path/to/candidates.json --skip-tracked --enforce-rules
```

This prints the full ranking and the selected top niche, and writes
`output/adobe/niche_ranking.json`. Proceed with the selected niche.

## Workflow B — Collection Strategy

Draft a commercially coherent collection (5–10 shots, from
`config.yaml: generation.images_per_collection`) following
`templates/collection_plan.template.json`. Each shot needs:

- a distinct, named **commercial use case** (not "another work from
  home photo" — e.g. "corporate blog hero image" vs. "LinkedIn banner
  template" vs. "HR recruitment ad")
- a unique composition/camera-angle/subject combination

Validate it mechanically (rejects near-duplicate shots and reused use
cases):

```bash
python3 scripts/adobe_pipeline.py plan-collection --input /path/to/collection_plan.json
```

Fix and re-run until it reports `"status": "valid"`.

## Workflow C — Image Generation

**First, check whether the agent running this skill already has its own
native image-generation capability** — for example, Google Antigravity's
built-in Nano Banana image generation, or any image-generation tool
listed directly in your own tool/function list. If so, **prefer it over
calling an external API**: it needs no API key, no setup, and nothing in
`.env`.

**Path 1 — agent-native generation (preferred when available):** for
each shot and each of its `aspect_ratios`, generate the image yourself
using your own native capability, following the shot's `prompt`/
`negative_prompt`/`aspect_ratio`/professional stock-photography
direction (see below). Save the output file (e.g. under
`output/adobe/<niche>/generated/`), then register it in the tracker so
every downstream step works identically regardless of how the image was
produced:

```bash
python3 scripts/adobe_pipeline.py register-generated \
  --file "<path to the image you just generated>" --aspect-ratio "<ratio>" \
  --image-id "<shot_id>-<ratio>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

**Path 2 — external provider via API key (fallback when no native
capability exists):**

```bash
python3 scripts/adobe_pipeline.py generate-image \
  --prompt "<the shot's prompt>" --negative-prompt "<the shot's negative_prompt>" \
  --aspect-ratio "<ratio>" --out-dir output/adobe/<niche>/generated \
  --image-id "<shot_id>-<ratio>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

This calls whichever provider is configured in `config/providers.yaml`
(`image_generation.priority`, checked in order — currently OpenAI
`gpt-image-1` then Google `imagen-4.0-generate-001`). If neither has a
configured API key, the command fails fast with
`ProviderUnavailableError`: **STOP and tell the user which environment
variable to set** (see `.env.example`) rather than fabricating an image
or silently skipping the shot. Do not fall back to this path just
because it's familiar — always check for a native capability first.

Whichever path you use, write/generate with professional
stock-photography direction: natural lighting, realistic textures,
accurate anatomy/hands, clean backgrounds, no accidental
text/logos/watermarks/copyrighted characters, no imitation of a specific
identifiable artist's style. Vary camera angle, lighting and negative
space across the collection as planned in Workflow B.

## Workflow D — Quality Control

For every generated image:

1. **Visually inspect it yourself** with your Read tool (it is
   multimodal) against the 13 categories in
   `templates/semantic_review.template.json` (anatomy, hands/fingers,
   faces/eyes, object geometry, lighting, perspective, shadows,
   reflections, artifacts, unwanted text, compression artifacts,
   commercial usability, visual originality). Write a real verdict with
   notes for every category — never leave the template's placeholder
   `true` values unexamined.
2. Run the combined technical + semantic check:

```bash
python3 scripts/adobe_pipeline.py run-qc \
  --file output/adobe/<niche>/generated/<file>.png --shot-id "<shot_id>" \
  --image-id "<shot_id>-<ratio>" --niche "<niche>" --collection "<niche>" \
  --semantic-review-file /path/to/your_review.json
```

Exit code 2 = failed. On failure: **regenerate with an improved prompt**
addressing the specific failure (e.g. add "five fingers, anatomically
correct hands" to the negative/positive prompt if hands failed), up to
`config.yaml: defaults.max_regenerate_attempts` times, then re-run QC.
Never upload an image that still fails after the retry budget — mark it
as permanently failed (status stays `qc_failed`) and move on; report it
in the final summary.

3. After all shots in the collection pass individually, check for
   accidental near-duplicates across the whole set:

```bash
python3 scripts/adobe_pipeline.py check-duplicates --hashes-file /path/to/phash_map.json
```

(Build `phash_map.json` as `{"shot_id": "<phash from the run-qc JSON output>"}`
for every passed image.) Any conflict reported must be resolved by
regenerating one of the pair with a more differentiated prompt.

## Workflow E — Image Processing

For every QC-passed image:

```bash
python3 scripts/adobe_pipeline.py process-image \
  --source output/adobe/<niche>/generated/<file>.png \
  --image-id "<shot_id>-<ratio>" --shot-id "<shot_id>" \
  --niche "<niche>" --collection "<niche>"
```

This converts to JPEG/sRGB, verifies 4–100MP and ≤45MB, and writes to
`output/adobe/<niche>/processed/` — the original generated file in
`generated/` is left untouched. It refuses to upscale (regenerate at
higher resolution instead if an image is ever below 4MP) and refuses to
silently exceed the file-size limit (it retries once at lower JPEG
quality, then raises an error you must report rather than hack around).

## Workflow F — SEO Metadata

Draft title, description, keywords (5–50, most important first — Adobe's
ranking weighs the first 10), category, and `commercial_use_case` for
every image, in natural English, following
`templates/metadata_batch.template.json`. Never include "generative AI"
wording, prompt/technical parameters, trademarked names, camera specs,
or keyword-stuff with unrelated trending terms.

```bash
python3 scripts/adobe_pipeline.py validate-metadata \
  --batch-file /path/to/metadata_batch.json --niche "<niche>" --collection "<niche>"
```

On rejection, fix the flagged entries and re-run. On success this writes
`output/adobe/<niche>/metadata.json` and
`output/adobe/<niche>/metadata_adobe.csv` (Adobe's bulk-metadata CSV
layout: Filename, Title, Keywords, Category, Releases).

## Workflow G — Adobe Stock Compliance

For every image, build a submission record per
`templates/adobe_submission.template.json` — in particular:

- `is_generative_ai`: true (set honestly)
- `generation_tool_commercial_rights_confirmed`: only set true after you
  have actually confirmed (or the user has confirmed) that the
  configured provider's terms permit commercial stock resale. **If this
  is unconfirmed, STOP and ask the user** — do not assume yes.
- `depicts_identifiable_person` / `people_are_fictional` and the
  property equivalents: judge honestly from the image; if genuinely
  ambiguous, STOP and ask rather than guessing a release requirement
  away.

```bash
python3 scripts/adobe_pipeline.py check-compliance \
  --submission-file /path/to/submission.json --image-id "<shot_id>-<ratio>" \
  --shot-id "<shot_id>" --niche "<niche>" --collection "<niche>"
```

Exit code 2 = blocked — the printed `blocking_reasons` tell you exactly
what to fix (add a release, change category, fix title wording, etc.).
Never bypass a blocking reason; only resolve it for real or drop the
asset from the submission batch.

## Workflow H — Automatic Upload

Only for images that passed Workflow D, E, F and G, and only if
`config.yaml: adobe.auto_upload` is true:

1. First run (or whenever the session is not already authenticated):

```bash
python3 scripts/adobe_pipeline.py login
```

This opens a real, visible Chromium window at the Contributor Portal
using a persistent profile in `.browser_profiles/adobe_stock/`. **If the
browser is not already logged in, STOP here and ask the user to
complete login (and any MFA/CAPTCHA) in that window** — the automation
never fills in credentials or attempts to bypass MFA/CAPTCHA. Re-run
`login` after they confirm, then continue.

2. Upload each compliant, processed image:

```bash
python3 scripts/adobe_pipeline.py upload \
  --file output/adobe/<niche>/processed/<file>.jpg \
  --title "<title>" --keywords "<comma,separated,keywords>" --category "<category>" \
  --image-id "<shot_id>-<ratio>" --shot-id "<shot_id>" --niche "<niche>" --collection "<niche>" \
  --people-fictional --property-fictional
```

(Add `--not-ai-generated` only if genuinely not AI-generated;
`--model-release <path>` / `--property-release <path>` if releases are
required and on file.)

If the Contributor Portal UI doesn't match the expected selectors, the
command reports `upload_failed` with an explanation that the UI may
have changed — **stop and report this to the user**, do not retry
blindly or try to reverse-engineer new selectors against a live
production site without telling them first.

## Workflow I — Submission Tracking

Everything above already writes to `reports/submissions_adobe.sqlite3`
via the tracker as it happens — there is no separate step. To report
status to the user:

```bash
python3 scripts/adobe_pipeline.py status                  # counts by status
python3 scripts/adobe_pipeline.py status --collection "<niche>"  # full detail
```

Never report a `status: uploaded` or an Adobe asset ID/URL that didn't
come from an actual `upload` command result. Do not invent approval
status, earnings, or download statistics — Adobe doesn't expose those
synchronously at upload time; report them only if/when you have
actually checked the Contributor Portal's dashboard for them.

## End-of-run report

Summarize for the user: niche selected and why (score), collection size,
how many images passed/failed QC (and why), how many were blocked by
compliance (and why), how many uploaded vs. pending-auth vs.
upload_failed, and the exact resume command if anything is incomplete.

## When to stop

Stop and ask the user, rather than guessing, when you hit:

- No image generation provider configured (`ProviderUnavailableError`)
- Adobe login/MFA/CAPTCHA needed
- Unconfirmed commercial-rights terms for the generation provider
- Genuinely ambiguous model/property release situations
- The Contributor Portal UI not matching expected selectors
- Any policy question not already answered by
  `references/adobe_stock_policy.md`
