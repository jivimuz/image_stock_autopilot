"""Path and project-root helpers shared by both skills.

Both generate-adobe and generate-envato scripts run from inside
.claude/skills/<name>/scripts/ or .agent/skills/<name>/scripts/, but the
real implementation lives in <repo_root>/stock-automation/{core,providers}.
This module finds that root reliably regardless of cwd.
"""
from __future__ import annotations

import os
from pathlib import Path

_MARKERS = ("core", "providers", "config")


def find_project_root(start: Path | None = None) -> Path:
    """Walk upward from `start` (default: this file) until a directory
    containing core/, providers/ and config/ is found."""
    here = (start or Path(__file__)).resolve()
    for candidate in [here] + list(here.parents):
        if all((candidate / marker).is_dir() for marker in _MARKERS):
            return candidate
    raise RuntimeError(
        "Could not locate stock-automation project root (expected core/, "
        "providers/ and config/ directories)."
    )


PROJECT_ROOT = find_project_root()
CONFIG_DIR = PROJECT_ROOT / "config"
OUTPUT_DIR = PROJECT_ROOT / "output"
REPORTS_DIR = PROJECT_ROOT / "reports"


def marketplace_output_dir(marketplace: str) -> Path:
    d = OUTPUT_DIR / marketplace
    d.mkdir(parents=True, exist_ok=True)
    return d


def ensure_dirs(*dirs: Path) -> None:
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)


def env_flag(name: str, default: bool = False) -> bool:
    val = os.environ.get(name)
    if val is None:
        return default
    return val.strip().lower() in ("1", "true", "yes", "on")
