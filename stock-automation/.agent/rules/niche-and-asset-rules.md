---
trigger: always_on
description: Mandatory niche research & asset-type rules for Adobe Stock, Shutterstock, and Envato skills
---

# Niche Research & Asset-Type Rules

Whenever running `/generate_adobe`, `/generate_shutterstock`, or `/generate_envato`, ALWAYS follow these rules from the very start of Workflow A (Market Research):

## 1. Adobe Stock (`/generate_adobe`)
- **Mandatory Niche Criteria:** At the beginning of every run, research and select a niche with **high buyer demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**. Reject oversaturated generic niches even if they are easy to generate.
- **Allowed Asset Types:** **`ai_image`** (photorealistic/editorial-style AI imagery) OR **`vector`** (scalable vector illustrations, icons, backgrounds, patterns, infographics).
- Set `"asset_type": "ai_image"` or `"asset_type": "vector"` on every candidate in `niche_candidates.json` and run `score-niches --skip-tracked --enforce-rules`.

## 2. Shutterstock (`/generate_shutterstock`)
- **Mandatory Niche Criteria:** At the beginning of every run, research and select a niche with **high buyer demand (`demand >= 75`) AND low competition (`competition_opportunity >= 70`)**.
- **Allowed Asset Types:** **`ai_image`** OR **`vector`** (note: per Shutterstock's official contributor policy in `core/compliance/shutterstock_rules.py`, third-party AI images remain restricted to internal `ai_preview` concepting while original human-created vectors/illustrations/photos are eligible for upload).
- Set `"asset_type": "ai_image"` or `"asset_type": "vector"` on every candidate in `niche_candidates.json` and run `score-niches --skip-tracked --enforce-rules`.

## 3. Envato (`/generate_envato`)
- **Mandatory Vector-Only Research:** For Envato, market research **MUST target vector graphics ONLY (`"asset_type": "vector"`)** — e.g. vector illustrations, icon packs, seamless vector patterns, isometric/flat vector scenes, vector infographics, UI vector elements (SVG/EPS/AI) — with strong demand (`demand >= 70`) and low competition (`competition_opportunity >= 65`).
- **Strictly Prohibited:** Do NOT research or select photography, AI stock photos, or any non-vector asset type for Envato. Any candidate whose `asset_type` is not `"vector"` is automatically marked ineligible and rejected by `score-niches --skip-tracked --enforce-rules`.
