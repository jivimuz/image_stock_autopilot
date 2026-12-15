# Niche Research & Asset-Type Rules

Whenever running `/generate_adobe`, `/generate_shutterstock`, `/generate_envato`, `/generate_vectezy`, `/generate_etsy`, or `/generate_magnific`, ALWAYS follow these rules from the very start of Workflow A (Market Research):

## 0. Default Creative Focus & Autonomous Execution (All Marketplaces)
- **Autonomous Execution:** Proceed end-to-end automatically (research, niche selection, asset rendering, QC, metadata, compliance, and portal upload/submission) without pausing to ask the user for confirmation between steps. Only stop on true hard blocks (CAPTCHA / bot verification, login/MFA, tax-form blocks, or policy violations).
- **Preferred Content Style (All Marketplaces):** Unless the user explicitly requests another style, **ALWAYS create vibrant, clean, cel-shaded flat-vector / kawaii-cartoon clipart & illustration style** (`"asset_type": "vector"`):
  - **Linework & Shading:** Crisp, uniform dark-brown/charcoal outlines (`#3B2820` / `#2E1E18`, rounded caps & joins), vibrant flat cel-shaded color fills, soft crescent shadow bands, crisp white glossy highlights, and rosy cheeks + sparkling eyes on cute animal/character mascots.
  - **Subjects (High Commercial Variety — Avoid Similar Content):** Fresh fruits & vegetables (kiwi, tomato, chili, eggplant, avocado, tropical fruit sets), adorable cartoon animals (chick, bunny, cat, octopus, bird, lion cub, koi fish, deer, camel), charming everyday objects (scooter, glass of water, gaming gear, botanical sprigs, flowers), and festive/seasonal mascots.
  - **Backgrounds:** Clean solid or soft pastel backgrounds (white, soft cream, pastel lime, mint/teal, sky blue, warm peach) — **vary background color and subject across every item in a batch** so assets look lively and never trigger "Similar Content" rejections.
- **Avoid by Default:** Do NOT default to abstract backgrounds, technical network/infographic diagrams, sterile monochrome icons, or PowerPoint decks unless explicitly requested.
- **Envato GraphicRiver Default Categories:** Target **`Logo Templates`** (`logo-templates/*`), **`Vectors`** (`vectors/decorative/decorative-symbols`, `vectors/objects/*`), or **`Icons`** (`icons`).

## 1. Adobe Stock (`/generate_adobe`)
- **Mandatory Niche Criteria:** At the beginning of every run, research and select a niche with **high buyer demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**. Reject oversaturated generic niches even if they are easy to generate.
- **Allowed Asset Types:** **`vector`** (default: vector logos, silhouettes, aesthetic emblems, badges, minimalist icons) OR **`ai_image`** (only if explicitly requested by the user).
- Set `"asset_type": "vector"` (or `"ai_image"` when requested) on every candidate in `niche_candidates.json` and run `score-niches --skip-tracked --enforce-rules`.

## 2. Shutterstock (`/generate_shutterstock`)
- **Mandatory Niche Criteria:** At the beginning of every run, research and select a niche with **high buyer demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**.
- **Allowed Asset Types:** **`vector`** (default: original non-AI vector logos, silhouettes, aesthetic emblems, minimalist icons rendered natively at ≥4.0 MP sRGB JPEG + optional EPS/SVG) OR **`ai_image`** (restricted to internal `ai_preview` only per Shutterstock policy).
- Set `"asset_type": "vector"` on every candidate in `niche_candidates.json` and run `score-niches --skip-tracked --enforce-rules`.

## 3. Envato (`/generate_envato`)
- **Mandatory Vector-Only Research:** For Envato, market research **MUST target vector graphics ONLY (`"asset_type": "vector"`)** — prioritizing **Logo Templates**, minimalist silhouettes, aesthetic emblems/badges, and icon packs (EPS 10 + SVG 1.1 + Transparent PNG) — with strong demand (`demand >= 70`) and low competition (`competition_opportunity >= 65`).
- **Budget-Friendly Pricing (Under $5 Target):** Always set the lowest competitive, affordable Regular License prices on GraphicRiver — aiming for **under $5 total purchase price** wherever the category allows:
  - **Vectors / Icons:** Regular License item price `$2–$3` (total purchase price `$3–$4`, under `$5`), Extended License item price `$20–$30`.
  - **Logo Templates:** Regular License item price `$3` (total purchase price `$4` if GraphicRiver allows `< $5` in that category; otherwise set to the exact lowest category minimum allowed by GraphicRiver).
- **Strictly Prohibited:** Do NOT research or select photography, AI stock photos, or any non-vector asset type for Envato. Any candidate whose `asset_type` is not `"vector"` is automatically marked ineligible and rejected by `score-niches --skip-tracked --enforce-rules`.

## 4. Vecteezy (`/generate_vectezy`)
- **Mandatory Niche Criteria:** Research and select a niche with **high buyer demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**.
- **Allowed Asset Types:** **`vector`** (default: original vector logos, silhouettes, emblems, greeting cards, and icons at ≥4.0 MP sRGB JPEG / EPS 10 / SVG) OR **`ai_image`** (only if explicitly requested, with mandatory AI disclosure checkbox + AI software name; never Editorial).
- **Strict Metadata Rules:** Unique Title **under 100 characters** (Title Case, no `. , ; !`), and **20–30** relevant English keywords (Vecteezy search indexes keywords only).
- Set `"asset_type": "vector"` (or `"ai_image"` when requested) on every candidate in `niche_candidates.json` and run `score-niches --skip-tracked --enforce-rules`.

## 5. Etsy Digital Downloads (`/generate_etsy`)
- **Mandatory Niche Criteria:** Research and select a digital download niche with **high buyer demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**.
- **Allowed Asset Types:** **`vector`** (default: curated SVG + EPS 10 + 300 DPI PNG bundles packaged in a `.zip` ≤ 20 MB with clean listing mockups) OR **`ai_image`** (only if explicitly requested, with mandatory AI disclosure in the listing description; never AI prompt bundles or AI-written instructional guides).
- **Budget-Friendly Pricing (Under $5 Target):** Default listing price **`$2.99–$4.99`** (under `$5`).
- **Strict Etsy SEO & File Rules:** Title ≤ 140 chars, 13 multi-word tags (each ≤ 20 chars), 1–5 downloadable files (≤ 20 MB each, filenames ≤ 70 chars using `A-Z 0-9 . _ -`, `.svg`/`.eps` inside `.zip`).

## 6. Magnific Contributor (`/generate_magnific`)
- **Mandatory Niche Criteria:** Research and select a niche with **high buyer demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**.
- **Allowed Asset Types:** **`vector`** (default: vibrant cel-shaded kawaii/cartoon clipart as **EPS + matching JPEG preview with exact same stem**, 4–100 MP, 2000–10000 px per side, sRGB) OR **`ai_image`** (JPEG only, with mandatory "Created by AI" / `_ai_generated` tag).
- **Contributor Approval Gate:** Account must be approved via `https://contributor.magnific.com/access-request` before upload (web portal or `sftp://uploads.magnific.com:60022`).
