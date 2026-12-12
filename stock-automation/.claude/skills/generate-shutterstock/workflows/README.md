# Workflow index — generate-shutterstock

The full, authoritative step-by-step instructions (with exact commands)
live in this skill's `SKILL.md`, one section per lettered workflow. This
file is a quick index so you can jump to a specific stage without
rereading the whole document, e.g. when resuming an interrupted run.

| Workflow | What it does | CLI subcommand(s) |
|---|---|---|
| A — Market Research | Score & select the strongest niche | `score-niches` |
| B — Collection Strategy | Plan a coherent, non-redundant shot list | `plan-collection` |
| C — Asset Intake / Concept Preview | Validate & register original photos (`validate-original`, `register-original`) OR generate internal `ai_preview` concepts (`register-preview`, `generate-preview`) | `validate-original`, `register-original`, `register-preview`, `generate-preview` |
| D — Quality Control | Technical + visual semantic QC, duplicate check | `run-qc`, `check-duplicates` |
| E — Image Processing | JPEG/sRGB export within Shutterstock's limits (≥4MP, ≤50MB) | `process-image` |
| F — SEO Metadata | Validate (7–50 keywords, 1–2 official categories) + export UTF-8 CSV | `validate-metadata` |
| G — Shutterstock Compliance | Hard AI-content gate + provenance, releases, category, technical checks | `check-compliance` |
| H — Automatic Upload | Browser-automated `submit.shutterstock.com` upload + bulk CSV metadata upload | `login`, `upload`, `upload-csv` |
| I — Submission Tracking | Query the SQLite tracker | `status` |

See `../SKILL.md` for the full instructions, stopping conditions, and
template file references for each step.
