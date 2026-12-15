"""Local storage inspection (/status) and cleanup (/reset_file).

Measures disk usage of generated/processed assets under output/,
tracker/log files under reports/, and browser session profiles under
.browser_profiles/. Provides a safe, auditable reset helper that removes
local output and report files while preserving directory structure
(.gitkeep) and keeping browser login sessions intact by default.
"""
from __future__ import annotations

import shutil
from pathlib import Path

from core.common.paths import OUTPUT_DIR, PROJECT_ROOT, REPORTS_DIR

MARKETPLACES = ("adobe", "envato", "shutterstock", "vecteezy", "etsy", "magnific")
BROWSER_PROFILES_DIR = PROJECT_ROOT / ".browser_profiles"
_PROFILE_SUBDIRS = {
    "adobe": "adobe_stock",
    "envato": "envato",
    "shutterstock": "shutterstock",
    "vecteezy": "vecteezy",
    "etsy": "etsy",
    "magnific": "magnific",
}


def format_bytes(num_bytes: int) -> str:
    """Format a byte count into a human-readable string."""
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def _scan_dir(path: Path, ignore_names: set[str] | None = None) -> dict:
    ignore = ignore_names or set()
    if not path.exists():
        return {"path": str(path), "file_count": 0, "size_bytes": 0, "size_human": "0 B"}
    file_count = 0
    size_bytes = 0
    for item in path.rglob("*"):
        if item.is_file() and item.name not in ignore:
            file_count += 1
            try:
                size_bytes += item.stat().st_size
            except OSError:
                pass
    return {
        "path": str(path),
        "file_count": file_count,
        "size_bytes": size_bytes,
        "size_human": format_bytes(size_bytes),
    }


def _validate_marketplace(marketplace: str | None) -> list[str]:
    if marketplace is None:
        return list(MARKETPLACES)
    mp = marketplace.strip().lower()
    if mp not in MARKETPLACES:
        raise ValueError(f"Unknown marketplace '{marketplace}'. Must be one of {MARKETPLACES}.")
    return [mp]


def get_storage_status(
    marketplace: str | None = None,
    output_dir: Path | None = None,
    reports_dir: Path | None = None,
    browser_profiles_dir: Path | None = None,
) -> dict:
    """Inspect local file count and disk size across output/, reports/,
    and .browser_profiles/."""
    targets = _validate_marketplace(marketplace)
    out_root = output_dir or OUTPUT_DIR
    rep_root = reports_dir or REPORTS_DIR
    prof_root = browser_profiles_dir or BROWSER_PROFILES_DIR

    outputs: dict[str, dict] = {}
    total_output_files = 0
    total_output_bytes = 0
    for mp in targets:
        info = _scan_dir(out_root / mp, ignore_names={".gitkeep"})
        outputs[mp] = info
        total_output_files += info["file_count"]
        total_output_bytes += info["size_bytes"]

    if marketplace is None:
        reports_info = _scan_dir(rep_root, ignore_names={".gitkeep"})
        profiles_info = _scan_dir(prof_root)
    else:
        mp = targets[0]
        db_file = rep_root / f"submissions_{mp}.sqlite3"
        rep_size = db_file.stat().st_size if db_file.exists() else 0
        reports_info = {
            "path": str(db_file),
            "file_count": 1 if db_file.exists() else 0,
            "size_bytes": rep_size,
            "size_human": format_bytes(rep_size),
        }
        profiles_info = _scan_dir(prof_root / _PROFILE_SUBDIRS[mp])

    removable_files = total_output_files + reports_info["file_count"]
    removable_bytes = total_output_bytes + reports_info["size_bytes"]
    grand_total_files = removable_files + profiles_info["file_count"]
    grand_total_bytes = removable_bytes + profiles_info["size_bytes"]

    return {
        "scope": marketplace or "all",
        "outputs": outputs,
        "output_total": {
            "file_count": total_output_files,
            "size_bytes": total_output_bytes,
            "size_human": format_bytes(total_output_bytes),
        },
        "reports": reports_info,
        "browser_profiles": profiles_info,
        "local_files_total": {
            "file_count": removable_files,
            "size_bytes": removable_bytes,
            "size_human": format_bytes(removable_bytes),
        },
        "grand_total_including_browser_profiles": {
            "file_count": grand_total_files,
            "size_bytes": grand_total_bytes,
            "size_human": format_bytes(grand_total_bytes),
        },
    }


def _clean_directory_contents(directory: Path, preserve_names: set[str], dry_run: bool) -> tuple[int, int, int]:
    """Delete files and subdirectories inside `directory` except `preserve_names`.
    Returns (deleted_files, deleted_dirs, freed_bytes)."""
    if not directory.exists():
        return 0, 0, 0

    deleted_files = 0
    deleted_dirs = 0
    freed_bytes = 0

    for entry in list(directory.iterdir()):
        if entry.name in preserve_names:
            continue
        if entry.is_dir():
            sub_info = _scan_dir(entry)
            deleted_files += sub_info["file_count"]
            freed_bytes += sub_info["size_bytes"]
            deleted_dirs += 1
            if not dry_run:
                shutil.rmtree(entry)
        elif entry.is_file() or entry.is_symlink():
            try:
                freed_bytes += entry.stat().st_size if entry.is_file() else 0
            except OSError:
                pass
            deleted_files += 1
            if not dry_run:
                entry.unlink()

    return deleted_files, deleted_dirs, freed_bytes


def reset_local_files(
    marketplace: str | None = None,
    include_reports: bool = True,
    include_browser_profiles: bool = False,
    dry_run: bool = False,
    output_dir: Path | None = None,
    reports_dir: Path | None = None,
    browser_profiles_dir: Path | None = None,
) -> dict:
    """Delete local generated/processed files and (by default) reports.

    Preserves `.gitkeep` markers and keeps `.browser_profiles/` intact
    unless `include_browser_profiles=True`.
    """
    targets = _validate_marketplace(marketplace)
    out_root = output_dir or OUTPUT_DIR
    rep_root = reports_dir or REPORTS_DIR
    prof_root = browser_profiles_dir or BROWSER_PROFILES_DIR

    deleted_files = 0
    deleted_dirs = 0
    freed_bytes = 0
    cleaned_paths: list[str] = []

    for mp in targets:
        mp_dir = out_root / mp
        f_cnt, d_cnt, b_cnt = _clean_directory_contents(mp_dir, {".gitkeep"}, dry_run=dry_run)
        deleted_files += f_cnt
        deleted_dirs += d_cnt
        freed_bytes += b_cnt
        if f_cnt or d_cnt:
            cleaned_paths.append(str(mp_dir))

    if include_reports:
        if marketplace is None:
            f_cnt, d_cnt, b_cnt = _clean_directory_contents(rep_root, {".gitkeep"}, dry_run=dry_run)
            deleted_files += f_cnt
            deleted_dirs += d_cnt
            freed_bytes += b_cnt
            if f_cnt or d_cnt:
                cleaned_paths.append(str(rep_root))
        else:
            db_file = rep_root / f"submissions_{targets[0]}.sqlite3"
            if db_file.exists():
                freed_bytes += db_file.stat().st_size
                deleted_files += 1
                cleaned_paths.append(str(db_file))
                if not dry_run:
                    db_file.unlink()

    if include_browser_profiles:
        if marketplace is None:
            f_cnt, d_cnt, b_cnt = _clean_directory_contents(prof_root, set(), dry_run=dry_run)
            deleted_files += f_cnt
            deleted_dirs += d_cnt
            freed_bytes += b_cnt
            if f_cnt or d_cnt:
                cleaned_paths.append(str(prof_root))
        else:
            prof_dir = prof_root / _PROFILE_SUBDIRS[targets[0]]
            if prof_dir.exists():
                info = _scan_dir(prof_dir)
                deleted_files += info["file_count"]
                deleted_dirs += 1
                freed_bytes += info["size_bytes"]
                cleaned_paths.append(str(prof_dir))
                if not dry_run:
                    shutil.rmtree(prof_dir)

    return {
        "status": "dry_run" if dry_run else "reset_complete",
        "scope": marketplace or "all",
        "dry_run": dry_run,
        "include_reports": include_reports,
        "include_browser_profiles": include_browser_profiles,
        "deleted_files": deleted_files,
        "deleted_dirs": deleted_dirs,
        "freed_bytes": freed_bytes,
        "freed_human": format_bytes(freed_bytes),
        "cleaned_paths": cleaned_paths,
        "preserved": [".gitkeep"] + ([] if include_browser_profiles else [".browser_profiles"]),
    }
