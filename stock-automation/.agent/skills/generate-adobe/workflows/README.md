# Workflow index — generate-adobe

The full, authoritative step-by-step instructions (with exact commands)
live in this skill's `SKILL.md`, one section per lettered workflow. This
file is a quick index so you can jump to a specific stage without
rereading the whole document, e.g. when resuming an interrupted run.

| Workflow | What it does | CLI subcommand(s) |
|---|---|---|
| A — Market Research | Score & select the strongest niche | `score-niches` |
| B — Collection Strategy | Plan a coherent, non-redundant shot list | `plan-collection` |
| C — Image Generation | Call the configured provider per shot/aspect ratio | `generate-image` |
| D — Quality Control | Technical + visual semantic QC, reject & regenerate | `run-qc`, `check-duplicates` |
| E — Image Processing | JPEG/sRGB export within Adobe's technical limits | `process-image` |
| F — SEO Metadata | Validate + export title/keywords/CSV | `validate-metadata` |
| G — Adobe Stock Compliance | AI disclosure, releases, category, keyword rules | `check-compliance` |
| H — Automatic Upload | Browser-automated Contributor Portal submission | `login`, `upload` |
| I — Submission Tracking | Query the SQLite tracker | `status` |

See `../SKILL.md` for the full instructions, stopping conditions, and
template file references for each step.
