---
name: status
description: Shows local disk usage (file counts and human-readable sizes) across output/ (Adobe Stock, Envato, Shutterstock), reports/ (SQLite trackers and logs), and .browser_profiles/, along with submission tracker summaries. Use when the user types /status or asks how much local storage / file size is currently used by stock-automation.
---

# /status — Local Storage & Pipeline Status

Run the status script to inspect how many local files exist and how much
disk space they currently occupy across `output/`, `reports/`, and
`.browser_profiles/`, together with per-marketplace submission counts:

```bash
python3 scripts/status.py
```

Optional flags:

- `--marketplace adobe|envato|shutterstock` — filter to a single marketplace
- `--json` — output raw JSON only

Present the result concisely to the user in a clear table showing:
1. Per-marketplace `output/` file count and size (`adobe`, `envato`, `shutterstock`)
2. `reports/` (SQLite submission trackers & logs) file count and size
3. Total local removable files size (what `/reset_file` would free)
4. `.browser_profiles/` size (saved login sessions — kept by default on reset)
5. Submission counts by status per marketplace (if any records exist)

If the user wants to free up disk space afterward, remind them they can
run `/reset_file`.
