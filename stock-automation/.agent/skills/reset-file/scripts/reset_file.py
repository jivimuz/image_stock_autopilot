#!/usr/bin/env python3
"""CLI for /reset_file — safely delete local output and report files."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve()
for parent in ROOT.parents:
    if (parent / "core").is_dir() and (parent / "providers").is_dir():
        sys.path.insert(0, str(parent))
        break

from core.common.storage import MARKETPLACES, reset_local_files  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Delete local stock-automation output and report files")
    parser.add_argument(
        "--marketplace",
        choices=MARKETPLACES,
        default=None,
        help="Optional marketplace filter (default: all)",
    )
    parser.add_argument(
        "--keep-reports",
        action="store_true",
        help="Keep reports/ (SQLite submission trackers and audit logs)",
    )
    parser.add_argument(
        "--include-browser-profiles",
        action="store_true",
        help="Also delete .browser_profiles/ (will require manual re-login)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview files and disk space that would be freed without deleting",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Confirm deletion (required when --dry-run is not set)",
    )
    args = parser.parse_args()

    if not args.dry_run and not args.yes:
        result = reset_local_files(
            marketplace=args.marketplace,
            include_reports=not args.keep_reports,
            include_browser_profiles=args.include_browser_profiles,
            dry_run=True,
        )
        result["message"] = "Dry run only. Re-run with --yes to actually delete these local files."
        print(json.dumps(result, indent=2))
        sys.exit(2)

    result = reset_local_files(
        marketplace=args.marketplace,
        include_reports=not args.keep_reports,
        include_browser_profiles=args.include_browser_profiles,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
