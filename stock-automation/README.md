# Stock Image Autopilot — Adobe Stock, Envato, Shutterstock, Vecteezy & Etsy Production Skills

Five independent AI Agent Skills — `generate-adobe`, `generate-envato`,
`generate-shutterstock`, `generate-vectezy`, and `generate-etsy` — that each
run a complete, auditable stock/digital-product production pipeline from one
command: `/generate_adobe`, `/generate_envato`, `/generate_shutterstock`,
`/generate_vectezy`, and `/generate_etsy`.

Both skills share infrastructure in `core/` and `providers/` (image
generation provider abstraction, QC, image processing, metadata
validation, submission tracking) but neither skill imports anything
from the other. Install either or both independently.

## What's real vs. what needs your input

| Capability | Status |
|---|---|
| Niche scoring/ranking (fixed rubric) | **Working**, pure Python, tested |
| Collection coherence validation (no duplicate shots/use-cases) | **Working**, tested |
| Image generation — agent-native path | **Working**, no API key — if your agent runtime has its own image-generation tool (e.g. Google Antigravity's built-in Nano Banana), SKILL.md has it generate directly and hand the file to `register-generated` / `register-preview` |
| Image generation — external provider path | **Working**, real HTTP calls to OpenAI `gpt-image-1` or Google `imagen-4.0` — fallback for agents with no native image tool; needs `OPENAI_API_KEY` or `GOOGLE_API_KEY` |
| Quality control (technical checks) | **Working**, real pixel analysis (PIL), tested |
| Quality control (anatomy/hands/faces/artifacts/etc.) | **Working**, but requires Claude's own visual inspection during the skill run — this is by design (see below), not a stub |
| Image processing (JPEG/sRGB export, size limits) | **Working**, tested |
| Metadata validation + CSV/JSON export | **Working**, tested |
| Adobe Stock compliance rules | **Working**, encodes real, sourced Adobe policy, tested |
| Envato eligibility gate | **Working**, encodes real, sourced Envato policy, tested — and **by design, currently blocks AI-generated stock photography from being submitted**, because that's what current policy requires |
| Shutterstock compliance gate | **Working**, encodes real, sourced Shutterstock Contributor policy, tested — **by design, blocks third-party AI-generated contributor submissions** (Shutterstock requires provable copyright ownership) and allows verified original human-created assets |
| Vecteezy compliance gate | **Working**, encodes real, sourced Vecteezy Contributor policy, tested — enforces Title <100 chars, 20–30 keywords, vector/photo technical limits, and mandatory AI software disclosure (non-Editorial) |
| Etsy compliance gate | **Working**, encodes real, sourced Etsy Digital Downloads policy, tested — enforces Title ≤140 chars, ≤13 tags (≤20 chars), 1–5 files (≤20 MB, `.svg`/`.eps` in `.zip`), and AI disclosure / Creativity Standards |
| Submission tracking (resumable, idempotent) | **Working**, SQLite-backed, tested |
| Local storage status & cleanup (`/status`, `/reset_file`) | **Working**, inspects file counts & disk usage across `output/`, `reports/`, `.browser_profiles/`, and safely resets local files (preserving `.gitkeep` & login sessions by default) |
| Adobe Stock upload | **Real Playwright automation written**, but needs your authenticated browser session (manual login/MFA) — not testable without a live Adobe Contributor account |
| Envato upload | **Real Playwright automation written**, but gated by the eligibility check above and needs your authenticated author.envato.com session |
| Shutterstock upload | **Real Playwright automation written** (single asset + bulk CSV metadata upload), gated by the compliance check above and needs your authenticated `submit.shutterstock.com` session |
| Vecteezy upload | **Real Playwright automation written**, gated by the Vecteezy compliance check above and needs your authenticated `contributors.vecteezy.com` session |
| Etsy digital listing | **Real Playwright automation written**, gated by the Etsy compliance check above and needs your authenticated `etsy.com/your/shops/me` session |

Nothing here fabricates a generated image, a QC pass, a compliance
pass, or an upload confirmation. Every failure mode (no API key, no
login, policy block, changed UI) raises a specific, named error instead.

## Directory structure

```
stock-automation/
├── .agent/skills/{generate-adobe,generate-envato,generate-shutterstock,generate-vectezy,generate-etsy,status,reset-file}/   # Google Antigravity
├── .claude/skills/{generate-adobe,generate-envato,generate-shutterstock,generate-vectezy,generate-etsy,status,reset-file}/  # Claude Code
│   ├── SKILL.md            # full workflow: /generate_adobe, /generate_envato, /generate_shutterstock, /generate_vectezy, /generate_etsy
│   ├── references/         # sourced marketplace policy docs
│   ├── workflows/          # quick workflow-letter → command index
│   ├── scripts/            # the pipeline CLI (adobe_pipeline.py / envato_pipeline.py / shutterstock_pipeline.py)
│   └── templates/          # JSON templates Claude fills in during a run
├── config/
│   ├── config.yaml          # defaults, generation settings, per-marketplace toggles
│   └── providers.yaml       # image-gen provider priority + marketplace URLs
├── providers/
│   ├── image_generation/    # provider-agnostic interface + OpenAI/Google implementations
│   ├── marketplace/         # adobe_stock.py, envato.py, shutterstock.py (Playwright upload automation)
│   └── research/            # (research itself is done by Claude's own tools; see SKILL.md)
├── core/
│   ├── niche_research/      # scoring rubric (demand 30%, competition 20%, ...)
│   ├── collection_planner/  # shot-list coherence validation
│   ├── image_quality/       # technical + semantic QC
│   ├── image_processing/    # JPEG/sRGB export
│   ├── metadata/            # title/keyword validation + Adobe/Envato/Shutterstock CSV export
│   ├── compliance/          # adobe_rules.py, envato_rules.py, shutterstock_rules.py — the policy engines
│   ├── submission_tracker/  # SQLite tracker, resumable/idempotent
│   └── common/              # logging, audit trail, retry, path discovery
├── output/{adobe,envato,shutterstock}/   # generated/original images, processed JPEGs, metadata, reports
├── reports/                 # submissions_*.sqlite3, audit_trail.jsonl, logs/
├── demo/                    # sample-data end-to-end demos (no API keys needed)
└── tests/                   # pytest suite, all passing
```

## Setup

```bash
cd stock-automation
pip install -r requirements.txt
playwright install chromium   # only needed for actual marketplace uploads
cp .env.example .env
# edit .env: set OPENAI_API_KEY and/or GOOGLE_API_KEY
```

The API key step is only needed if your agent runtime has **no** native
image-generation tool of its own. If it does (e.g. Google Antigravity's
built-in Nano Banana image generation), skip `.env` entirely — SKILL.md
instructs the agent to check for and prefer that native capability
first, registering the result with `register-generated`/
`register-preview` instead of calling an external API.

### Installing the skills

**Option A — Claude Code plugin marketplace (works from any project):**

```
/plugin marketplace add jivimuz/image_stock_autopilot
/plugin install stock-automation@image-stock-autopilot
```

This reads `.claude-plugin/marketplace.json` at the repo root, which
points at the `stock-automation` plugin (`.claude-plugin/plugin.json` +
`skills/`, a set of symlinks into `.claude/skills/` so there is one
source of truth). Once installed, every skill below is available in
**any** Claude Code project, not just when this repo is your working
directory — `core/common/paths.py` locates its own `core/`, `providers/`
and `config/` directories relative to the script file itself, so it
resolves correctly wherever Claude Code places the installed plugin.

**Option B — project-local (no install step):** the
`.claude/skills/generate-adobe/` and `.claude/skills/generate-envato/`
directories are already in the Claude Code skill format — if this repo
is your project root (or symlinked/copied into one), Claude Code picks
them up automatically with no `/plugin` command needed.

Run `/generate_adobe` or `/generate_envato` (or any of the other skills
below) in a Claude Code session either way.

**Google Antigravity:** copy (or symlink) `.agent/skills/generate-adobe/`
and `.agent/skills/generate-envato/` into your Antigravity workspace's
agent-skills directory the same way. The content is identical to the
Claude Code version — same scripts, same core/providers dependency.

Both skill directories are self-contained copies; editing one does not
automatically update the other — re-run:

```bash
cp -r .claude/skills/generate-adobe/. .agent/skills/generate-adobe/
cp -r .claude/skills/generate-envato/. .agent/skills/generate-envato/
cp -r .claude/skills/generate-shutterstock/. .agent/skills/generate-shutterstock/
cp -r .claude/skills/status/. .agent/skills/status/
cp -r .claude/skills/reset-file/. .agent/skills/reset-file/
```

after making changes to keep them in sync.

## Running the demo (no API keys required)

```bash
python3 demo/run_demo_adobe.py
python3 demo/run_demo_envato.py
python3 demo/run_demo_shutterstock.py
```

Each demo drives the real, unmodified pipeline CLI end-to-end against
sample data, with image *generation* alone replaced by a locally
synthesized placeholder image (clearly labeled `[SIMULATED]` in the
output) so it needs no network access or API key. Everything
downstream — QC (including a real reject-then-regenerate cycle),
image processing, metadata validation, compliance/eligibility checks,
and submission tracking — is the real code running against that
placeholder image's real pixels. The Envato demo additionally proves,
with real assertions, that:

- a numerically higher-scoring but policy-ineligible "AI stock photo"
  niche is never auto-selected over an eligible one, and
- an attempt to submit AI-generated content as a downloadable item is
  hard-blocked (exit code 4) by the eligibility gate *before* any
  browser is opened — even when every other field is "ideal".

## Running the real pipeline

Once you have at least one image-generation API key in `.env` and (for
uploads) have completed one manual login in the automation's browser
profile, invoke the skill from inside Claude Code / Antigravity:

```
/generate_adobe
/generate_envato
/generate_shutterstock
/status
/reset_file
```

The agent follows that skill's `SKILL.md` top to bottom — market
research (its own web search), niche selection, collection planning,
generation, QC, processing, metadata, compliance, and upload — stopping
only at the explicit conditions each SKILL.md lists (missing
credentials, login/MFA needed, ambiguous legal/release questions, or a
marketplace UI change).

You can also drive any single stage by hand for debugging:

```bash
python3 .claude/skills/generate-adobe/scripts/adobe_pipeline.py status
python3 .claude/skills/generate-envato/scripts/envato_pipeline.py status
python3 .claude/skills/generate-shutterstock/scripts/shutterstock_pipeline.py status
python3 .claude/skills/status/scripts/status.py
python3 .claude/skills/reset-file/scripts/reset_file.py --dry-run
python3 .claude/skills/reset-file/scripts/reset_file.py --yes
```

## Tests

```bash
cd stock-automation
python3 -m pytest tests/ -v
```

47 tests covering the niche scorer, collection-coherence validator,
image QC (technical + semantic-review validation + near-duplicate
detection), image processing, metadata validation, both compliance
engines, and the submission tracker.

## Why Envato almost always blocks AI-generated stock photography

This isn't a bug or an overly conservative default — it's current
Envato policy, sourced and documented in
`.claude/skills/generate-envato/references/envato_policy.md`:
new author applications are paused (with Stock Photography explicitly
excluded from at least one reopening plan), and AI-generated content
can never be the downloadable product on Envato, only ever an item
preview. Since a stock photo *is* its own downloadable file (unlike,
say, a code template with a separate preview), there's no route for an
AI-generated image to ever be the shippable Envato product today. The
pipeline enforces this in code (`core/compliance/envato_rules.py`), not
just in a prompt, so it can't be talked around.

## Security notes

- No credentials are ever logged — `core/common/logging_utils.py`
  redacts any field whose key looks like a secret before writing to the
  audit trail.
- `.env` and `.browser_profiles/` (which hold real session cookies) are
  gitignored.
- Browser automation never fills in credentials and never attempts to
  bypass MFA or CAPTCHA — it always pauses for the human.
