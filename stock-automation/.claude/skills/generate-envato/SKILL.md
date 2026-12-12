---
name: generate_envato
description: Runs the Envato market production pipeline end-to-end from a single command — market research, eligible niche/asset planning, AI-preview generation, original-asset validation, metadata, and a strict eligibility gate before any submission, honoring Envato's current paused author applications and AI-generated-content restrictions. Use when the user types /generate_envato or asks to research, prepare, and submit assets to Envato.
---

# /generate_envato — Envato-compliant production pipeline

You are driving an Envato asset-production pipeline. Execute Workflows
A–F below in order without pausing between steps, **except** that
Workflow F (the eligibility gate) is a hard stop by design: as of the
last verified policy check, it will almost always block any attempt to
submit AI-generated imagery as a downloadable product, because that is
currently prohibited outright. That is not a bug to work around — it is
the correct, intended outcome. Read `references/envato_policy.md` in
this skill directory before the first run of a session; it is the
authoritative, sourced summary every later step assumes.

All scripts referenced below live in `scripts/envato_pipeline.py`
(relative to this SKILL.md's directory) and import the shared
implementation in `<repo_root>/stock-automation/{core,providers}`.

## The one rule that overrides everything else

**An AI-generated image can never be submitted to Envato as the
downloadable product in this pipeline.** `core/compliance/envato_rules.py`
enforces this in code, not just in this prompt — `providers/marketplace/envato.py`'s
`upload_original_asset()` calls `check_eligibility()` first and raises
`EnvatoNotEligibleError` before touching a browser if the asset's role
is anything other than `original_downloadable` with real human
provenance. Do not attempt to relabel an AI-generated asset's role, do
not attempt an alternate upload route, and do not tell the user
something was submitted when it was not.

## Idempotency / resuming

```bash
python3 scripts/envato_pipeline.py status
```

reads `reports/submissions_envato.sqlite3`. Skip niches/assets already
produced (`score-niches --skip-tracked`) unless the user asks to redo
them.

## Workflow A — Envato Market Research

> **Mandatory Rule (Vector Graphics ONLY):**
> For Envato, market research **MUST focus exclusively on vector graphics (`"asset_type": "vector"`)** — e.g., vector illustrations, icon packs, seamless vector patterns, flat/isometric vector scenes, vector infographics, UI vector badges/elements (SVG/EPS/AI) — prioritizing **high demand (`demand >= 70`) and low competition (`competition_opportunity >= 65`)**.
> Every candidate MUST specify `"asset_type": "vector"`. Non-vector candidates (`ai_image`, `photo`, etc.) are automatically rejected.

Use your own WebSearch/WebFetch tools to research:

- Commercial asset demand and marketplace trends on Envato Market /
  Envato Elements
- Popular creative categories and buyer requirements
- Visual styles currently selling well
- Content gaps and competition
- **Which categories are actually open for new submissions right now**
  for an author with an existing approved account — this changes over
  time, so re-check `references/envato_policy.md`'s source URLs rather
  than assuming last session's answer still holds

Score candidates into `templates/niche_candidates.template.json`'s
shape, same rubric as generate-adobe (demand 30%, competition_opportunity
20%, commercial_usefulness 20%, visual_differentiation 15%,
production_feasibility 15%), then:

```bash
python3 scripts/envato_pipeline.py score-niches --input /path/to/candidates.json --skip-tracked --enforce-rules
```

**Never select "Stock Photography"** as the niche's category here — it
is explicitly excluded from current reopening plans (see
`references/envato_policy.md`). Pick the strongest *eligible* category
instead.

## Workflow B — Asset Planning

For the selected niche, draft an asset plan per
`templates/asset_plan.template.json`, classifying every planned asset
into exactly one role:

- `ai_preview` — AI-generated, used only internally to visualize a
  concept or market-research direction; **never submitted**.
- `original_downloadable` — genuinely human-created or user-supplied
  material being considered as the actual product.
- `research_reference` — reference material, never submitted anywhere.

```bash
python3 scripts/envato_pipeline.py plan-assets --input /path/to/asset_plan.json
```

This mechanically rejects any asset marked `is_ai_generated: true` with
`role: original_downloadable` — fix the misclassification and re-run
rather than arguing with the rejection.

## Workflow C — Image Generation (previews only)

**First, check whether the agent running this skill already has its own
native image-generation capability** (e.g. Google Antigravity's built-in
Nano Banana image generation, or any image-generation tool in your own
tool list). Prefer it — no API key needed.

**Path 1 — agent-native generation (preferred when available):**
generate each `ai_preview` asset yourself with your own capability, save
the file (e.g. under `output/envato/<niche>/previews/`), then register
it:

```bash
python3 scripts/envato_pipeline.py register-preview \
  --file "<path to the image you just generated>" --aspect-ratio "<ratio>" \
  --asset-id "<asset_id>" --niche "<niche>" --collection "<niche>"
```

**Path 2 — external provider via API key (fallback):** for `ai_preview`
assets only:

```bash
python3 scripts/envato_pipeline.py generate-preview \
  --prompt "<prompt>" --negative-prompt "<negative prompt>" --aspect-ratio "<ratio>" \
  --out-dir output/envato/<niche>/previews --asset-id "<asset_id>" \
  --niche "<niche>" --collection "<niche>"
```

Same provider abstraction and failure behavior as generate-adobe
(`ProviderUnavailableError` if no provider is configured — stop and tell
the user which environment variable to set). Whichever path you use,
use professional-quality prompts/generation (natural lighting, accurate
anatomy, clean composition, no accidental text/logos/watermarks) even
though these are previews — sloppy previews are still a bad user
experience internally. Either path still only ever produces
`role: ai_preview` — neither registers an asset as eligible for
submission.

Run the same QC as generate-adobe on every preview (visual inspection +
script):

```bash
python3 scripts/envato_pipeline.py run-qc \
  --file output/envato/<niche>/previews/<file>.png --shot-id "<asset_id>" \
  --asset-id "<asset_id>" --niche "<niche>" --collection "<niche>" \
  --semantic-review-file /path/to/your_review.json
```

## Workflow D — Original Asset Validation

If (and only if) the user supplies original photography or other
human-created material intended as the actual downloadable product,
fill in `templates/original_asset.template.json` honestly — do not mark
`ownership_confirmed` or `commercial_rights_confirmed` true without
real evidence the user gave you — then:

```bash
python3 scripts/envato_pipeline.py validate-original --asset-file /path/to/original_asset.json
```

Exit code 2 = ineligible as an original asset; report exactly which
field is missing. Only an asset that passes this may ever reach
Workflow F with `role: original_downloadable`.

## Workflow E — Metadata

For whichever assets are heading toward actual submission (i.e.
`original_downloadable` assets that passed Workflow D), draft title,
description, keywords, category and release info per
`templates/metadata_batch.template.json` in natural, professional
English. **Never claim `is_ai_generated: false` unless provenance was
actually verified in Workflow D** — do not default it to false just
because the user didn't say otherwise.

```bash
python3 scripts/envato_pipeline.py validate-metadata --batch-file /path/to/metadata_batch.json \
  --niche "<niche>" --collection "<niche>"
```

(Uses the same validator as generate-adobe; writes
`output/envato/<niche>/metadata_envato.csv` in Envato's item-metadata
layout.)

## Workflow F — Submission Eligibility Gate

For every asset being considered for actual submission, build
`templates/envato_submission.template.json` honestly — in particular
`author_status.is_existing_approved_author` must reflect real, verified
account status, never an assumption — then:

```bash
python3 scripts/envato_pipeline.py check-eligibility \
  --submission-file /path/to/submission.json --asset-id "<asset_id>" \
  --niche "<niche>" --collection "<niche>"
```

This checks, in order: (1) existing approved author account, (2)
category approved for that account, (3) category currently open for
submissions, (4) Stock-Photography exclusion, (5) the AI-content rule
(blocks outright if `is_ai_generated` and role isn't `ai_preview`), (6)
for `original_downloadable`: provenance, commercial rights, releases,
technical requirements.

**If any mandatory requirement fails** (exit code 2): stop the upload
path for that asset, save the prepared files locally (already done by
earlier workflows under `output/envato/<niche>/`), and keep the
compliance report this command writes to
`output/envato/<niche>/<asset_id>_compliance_report.json`. Explain the
exact blocking reason(s) to the user. **Do not attempt any alternative
upload route to work around the block** — there isn't one, and trying
to find one would violate Envato's policy.

If (and only if) everything passes — which currently requires a real,
existing, approved Envato author account in a category open for
submissions, submitting genuinely original material — proceed to
upload:

1. First-time or fresh session:

```bash
python3 scripts/envato_pipeline.py upload \
  --submission-file /path/to/submission.json --file <processed file path> \
  --title "<title>" --description "<description>" --tags "<comma,separated,tags>" \
  --asset-id "<asset_id>" --niche "<niche>" --collection "<niche>"
```

This calls `gate_or_raise()` again internally before touching the
browser (defense in depth — never relies on the earlier
`check-eligibility` call alone). It opens a real, visible Chromium
window against `author.envato.com` using a persistent profile in
`.browser_profiles/envato/`. If not logged in, it returns
`status: login_required` — **stop and ask the user to log in manually**
(including any MFA), then re-run.

2. If the author.envato.com UI doesn't match expected selectors, the
command reports `upload_failed` with an explanation — **stop and report
this**, do not improvise new selectors against the live site without
telling the user.

## Submission Tracking

```bash
python3 scripts/envato_pipeline.py status
python3 scripts/envato_pipeline.py status --collection "<niche>"
```

Never report an item as submitted, approved, earning money, or having
downloads unless an actual `upload` call (or a status check you
performed against the real site) said so.

## End-of-run report

Always tell the user plainly: which assets were produced as previews
only (and why, citing the policy), which original assets (if any) were
submitted or why they were blocked, and the exact file locations of
everything prepared, even when nothing could be uploaded.

## When to stop

- No image generation provider configured
- No verifiable existing-approved-author evidence from the user
- A category the user wants turns out closed/excluded
- Ambiguous ownership/rights on user-supplied "original" material
- Envato login/MFA/CAPTCHA needed
- author.envato.com UI not matching expected selectors
- Any policy question not already answered by
  `references/envato_policy.md`
