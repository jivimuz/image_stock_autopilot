# Envato Author & AI-Content Policy Reference

Last verified: 2026-12-11, via Envato Help Center search snippets.
`help.author.envato.com` was not directly reachable from the build
environment that produced this skill — **re-fetch both source URLs
directly before relying on this file in a live run**, and update
`core/compliance/envato_rules.py`'s `AS_OF` constant when you do.

Primary sources:
- https://help.author.envato.com/hc/en-us/articles/53981083605913-Author-applications-are-paused
- https://help.author.envato.com/hc/en-us/articles/13313674070681-AI-generated-content-policy-for-Market-and-Elements/

## Author applications

- New author applications/sign-ups are **paused**.
- Reopening has been announced and pushed back multiple times with
  conflicting dates across different help-center revisions.
- At least one officially indexed revision explicitly listed **Stock
  Photography as NOT included** among the categories under
  consideration for reopening.
- **Conclusion enforced by this skill:** treat author status as
  "not eligible" unless the user supplies verifiable evidence of an
  **existing, already-approved** author account in a category that is
  **currently open** for new submissions. The pipeline never assumes
  eligibility and never attempts to create or imply an account.

## AI-generated content policy

- AI-generated content **cannot** be sold as a **standalone item**, or
  as the **primary component of an item's downloadable file**, across
  Market and Elements, for **any** content type.
- AI-generated content **is allowed only in item previews** — never in
  the actual download.
- Envato has also been piloting narrow, Envato-run programs (e.g. a
  partnership for AI image generation, a test of AI stock video using
  Envato-created content) — these are **not** a general-access route
  for third-party author uploads and are **not** relied upon by this
  skill.

## Why this blocks AI-generated stock photography specifically

For most Envato product types (site templates, plugins, etc.) there's a
real distinction between a "preview" (screenshots, a demo) and the
"download" (the actual code/asset). For **stock photography, the image
file itself is the product** — there is no separate preview vs. download
split. That means an AI-generated image can never be the shippable
Envato "item" here; it can only ever be:

- an internal **concept/preview** asset (never submitted), or
- a reference used to plan what original, human-created photography to
  shoot/license instead.

`core/compliance/envato_rules.py` encodes exactly this and is the single
source of truth the pipeline checks before any upload attempt — nothing
in `config/config.yaml` can override it.

## What CAN be submitted

Only genuinely original, human-created material (your own photography,
or material you hold verified commercial rights to) that also clears:

1. An existing, approved author account, in a category that is
   currently open for submissions.
2. Ownership/provenance verification.
3. Commercial rights confirmation.
4. Any required model/property releases.
5. Envato's current technical requirements for that category.

If all five hold, `providers/marketplace/envato.py` drives the real
author.envato.com submission form via Playwright, the same
pattern used for Adobe — login/MFA always done by the human.
