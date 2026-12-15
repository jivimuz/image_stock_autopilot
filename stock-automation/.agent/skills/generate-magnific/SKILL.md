---
name: generate_magnific
description: Runs the Magnific Contributor (formerly Freepik Contributor) production pipeline end-to-end from a single command — market research, niche selection, cel-shaded kawaii/cartoon vector EPS + matching JPEG preview generation (exact same basename), quality control (4-100 MP, 2000-10000 px per side), Magnific SEO metadata (English Title <=100 chars, 5-50 keywords, _ai_generated tag if AI) & CSV export, Magnific compliance gate (including contributor approval check), and (if approved & authenticated) upload via contributor.magnific.com or SFTP (sftp://uploads.magnific.com:60022). Use when the user types /generate_magnific or asks to research, generate, and submit assets to Magnific Contributor.
---

# /generate_magnific — Autonomous Magnific Contributor Pipeline

You are driving an end-to-end **Magnific Contributor** (formerly Freepik
Contributor) production pipeline. Execute Workflows A–I in order without
pausing between steps, except at explicit STOP conditions (contributor
application pending at `/access-request`, login/MFA/CAPTCHA, or compliance
blocks).

All scripts live in `scripts/magnific_pipeline.py` and import shared
modules in `<repo_root>/stock-automation/{core,providers}`.

## Key Magnific Contributor Rules (Non-Negotiable)

- **Contributor Approval Required:** New accounts must first complete the
  application at `https://contributor.magnific.com/access-request` and
  receive email approval from Magnific before uploads are accepted.
- **Default Creative Style (`vector`):** Follow the global permanent style
  in `rules/niche-and-asset-rules.md` — **vibrant cel-shaded flat-vector /
  kawaii cartoon clipart** with uniform dark-brown outlines, cel-shading,
  glossy highlights, and varied subjects/backgrounds.
- **Vector Pairing Rule (Strict):** Every `.eps` vector file **MUST** be
  paired with a companion `.jpg` preview having the **EXACT same filename
  stem** (e.g., `item-001.eps` + `item-001.jpg`):
  - EPS: RGB, `<= 80 MB`, clean layers, no messy Live Trace.
  - Companion JPEG Preview: `4–100 MP`, `2,000–10,000 px` per side, sRGB.
- **Standalone Photos / AI Images:** JPEG/JPG only (`2,000–10,000 px` per
  side, `4–100 MP`, sRGB, `<= 80 MB`). Standalone PNG/SVG are not accepted.
- **AI Disclosure:** If `is_ai_generated=true`, MUST flag "Created by AI"
  and include `_ai_generated` tag in `metadata_magnific.csv`.
- **Metadata:** Concise English Title (`35–100` chars, max `100`), `5–50`
  relevant English keywords, no trademarks.
- **Upload Channels:** Web portal (`https://contributor.magnific.com/`) or
  unified SFTP server (`sftp://uploads.magnific.com`, port `60022`).

## Workflows A–I

1. **Status:** `python3 scripts/magnific_pipeline.py status`
2. **Workflow A (Research & Score):** `python3 scripts/magnific_pipeline.py score-niches --input candidates.json --skip-tracked --enforce-rules` (`demand >= 75`, `competition_opportunity >= 70`)
3. **Workflow B–C (Render EPS + Companion JPG Pair):** Render pure vector `.eps` + matching `3000×2000` (`6.0 MP`) sRGB `.jpg` with identical stem into `output/magnific/<niche>/`, then run `register-original`.
4. **Workflow D–E (Visual Inspection, QC & Processing):** Inspect contact sheet with Read, run `run-qc` + `check-duplicates` + `process-image`.
5. **Workflow F (Metadata & CSV):** `python3 scripts/magnific_pipeline.py validate-metadata --batch-file batch.json --niche "<niche>" --collection "<niche>"` → writes `metadata_magnific.csv`.
6. **Workflow G (Compliance Gate):** `python3 scripts/magnific_pipeline.py check-compliance --submission-file sub.json --image-id "<id>" --shot-id "<id>" --niche "<niche>" --collection "<niche>"`
7. **Workflow H (Upload):** Upload paired `.eps` + `.jpg` (+ `metadata_magnific.csv`) via `https://contributor.magnific.com/` or SFTP `sftp://uploads.magnific.com:60022` once contributor access is approved.
8. **Workflow I (Report):** Report niche, score, QC/compliance results, upload status, and clickable links to all `.eps`, `.jpg`, and `metadata_magnific.csv`.

## When to Stop

- Account is still on `https://contributor.magnific.com/access-request` (application not yet submitted/approved)
- Login / MFA / CAPTCHA required
- Compliance gate failure (missing EPS+JPG matching pair, PNG/SVG standalone, title >100 chars, etc.)
