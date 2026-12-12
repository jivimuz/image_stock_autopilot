#!/usr/bin/env python3
"""CLI for /status — inspect local file sizes and submission counts."""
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

from core.common.storage import MARKETPLACES, get_storage_status  # noqa: E402
from core.submission_tracker import tracker  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect local file sizes and submission status")
    parser.add_argument(
        "--marketplace",
        choices=MARKETPLACES,
        default=None,
        help="Optional marketplace filter (default: all)",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="Print JSON output")
    args = parser.parse_args()

    storage = get_storage_status(marketplace=args.marketplace)
    targets = [args.marketplace] if args.marketplace else list(MARKETPLACES)
    submissions = {mp: tracker.summary(mp) for mp in targets}
    payload = {"storage": storage, "submissions": submissions}

    if args.as_json:
        print(json.dumps(payload, indent=2))
        return

    print(f"=== Stock Automation Local Status (scope: {storage['scope']}) ===")
    for mp, info in storage["outputs"].items():
        print(f"  output/{mp:<13} : {info['file_count']:>5} files  ({info['size_human']})")
    rep = storage["reports"]
    print(f"  reports/             : {rep['file_count']:>5} files  ({rep['size_human']})")
    tot = storage["local_files_total"]
    print(f"  ----------------------------------------------------")
    print(f"  Total local files    : {tot['file_count']:>5} files  ({tot['size_human']})")
    prof = storage["browser_profiles"]
    print(f"  .browser_profiles/   : {prof['file_count']:>5} files  ({prof['size_human']})  [login sessions]")
    grand = storage["grand_total_including_browser_profiles"]
    print(f"  Grand total          : {grand['file_count']:>5} files  ({grand['size_human']})")

    print("\n=== Submission Tracker ===")
    for mp, counts in submissions.items():
        if counts:
            summary_str = ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        else:
            summary_str = "(empty)"
        print(f"  {mp:<13} : {summary_str}")


if __name__ == "__main__":
    main()
