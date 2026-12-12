#!/usr/bin/env python3
"""CLI entry points for the /generate_shutterstock pipeline.

Mirrors generate-adobe and generate-envato's CLI architecture while
enforcing Shutterstock's contributor policy in
core/compliance/shutterstock_rules.py:
  - Third-party AI-generated images may ONLY be registered/generated as
    `role=ai_preview` (internal creative-direction / shot-list concept)
    and are hard-blocked from upload (exit code 4).
  - Original human-created images (`role=original_submission`,
    `is_ai_generated=False`) pass through QC, JPEG/sRGB processing,
    Shutterstock metadata & CSV export (7-50 keywords, 1-2 official
    categories), compliance gating, and Playwright upload to
    submit.shutterstock.com.

Run `python3 shutterstock_pipeline.py <subcommand> --help` for details.
"""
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

from core.collection_planner.planner import assert_valid_collection, load_collection  # noqa: E402
from core.common.logging_utils import audit_event, get_logger  # noqa: E402
from core.common.paths import marketplace_output_dir  # noqa: E402
from core.compliance.shutterstock_rules import (  # noqa: E402
    AssetRole,
    MAX_KEYWORDS,
    MIN_KEYWORDS,
    ShutterstockSubmissionInput,
    check_submission,
    normalize_category,
)
from core.image_processing.processor import process_image  # noqa: E402
from core.image_quality.qc import build_quality_report, check_near_duplicates, save_quality_report  # noqa: E402
from core.metadata.generator import ImageMetadata, save_metadata_json, save_shutterstock_csv  # noqa: E402
from core.niche_research.scorer import load_candidates, rank_candidates, select_top_niche, write_ranking_report  # noqa: E402
from core.submission_tracker import tracker  # noqa: E402
from providers.image_generation.base import ImageGenerationRequest  # noqa: E402
from providers.image_generation.registry import get_configured_provider  # noqa: E402

MARKETPLACE = "shutterstock"
SKILL_NAME = "generate-shutterstock"
logger = get_logger("shutterstock_pipeline")


def cmd_score_niches(args: argparse.Namespace) -> None:
    candidates = load_candidates(args.input)
    excluded = tracker.niches_already_produced(MARKETPLACE) if args.skip_tracked else set()
    ranked = rank_candidates(candidates, marketplace=MARKETPLACE)
    out_dir = marketplace_output_dir(MARKETPLACE)
    write_ranking_report(ranked, out_dir / "niche_ranking.json")
    top = select_top_niche(
        candidates, exclude=excluded, marketplace=MARKETPLACE, enforce_rules=args.enforce_rules
    )
    audit_event(SKILL_NAME, "research", "niche_selected", {"niche": top["name"], "score": top["weighted_score"]})
    print(json.dumps({"ranked": ranked, "selected": top}, indent=2))


def cmd_plan_collection(args: argparse.Namespace) -> None:
    collection = load_collection(args.input)
    assert_valid_collection(collection, min_shots=args.min_shots)
    out_dir = marketplace_output_dir(MARKETPLACE) / collection.niche.replace(" ", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "collection_plan.json"
    dest.write_text(Path(args.input).read_text(encoding="utf-8"), encoding="utf-8")
    audit_event(SKILL_NAME, "planning", "collection_validated", {
        "niche": collection.niche, "shots": len(collection.shots),
    })
    print(json.dumps({
        "status": "valid",
        "niche": collection.niche,
        "shot_count": len(collection.shots),
        "saved_to": str(dest),
    }, indent=2))


def cmd_validate_original(args: argparse.Namespace) -> None:
    """Validates user-supplied original photography/illustration against
    ownership, rights, and technical requirements before registering it
    for Shutterstock submission."""
    data = json.loads(Path(args.asset_file).read_text(encoding="utf-8"))
    required = ["ownership_confirmed", "commercial_rights_confirmed", "technical_requirements_met"]
    missing = [f for f in required if not data.get(f)]
    if data.get("is_ai_generated"):
        missing.append("is_ai_generated_must_be_false_for_shutterstock")
    result = {"asset_id": data.get("asset_id"), "eligible_as_original": not missing, "missing": missing}
    audit_event(SKILL_NAME, "validation", "original_asset_validated", result)
    print(json.dumps(result, indent=2))
    if missing:
        sys.exit(2)


def cmd_register_original(args: argparse.Namespace) -> None:
    """Registers a user-supplied, original human-created image in the
    Shutterstock submission tracker."""
    file_path = Path(args.file)
    if not file_path.exists():
        print(json.dumps({"status": "error", "error": f"File not found: {file_path}"}, indent=2))
        sys.exit(1)
    audit_event(SKILL_NAME, "intake", "original_asset_registered", {
        "shot_id": args.shot_id, "image_id": args.image_id, "file": str(file_path),
        "role": AssetRole.ORIGINAL_SUBMISSION.value,
    })
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=str(file_path),
        status="generated",
    ))
    print(json.dumps({
        "status": "registered",
        "role": AssetRole.ORIGINAL_SUBMISSION.value,
        "file": str(file_path),
        "image_id": args.image_id,
    }, indent=2))


def cmd_generate_preview(args: argparse.Namespace) -> None:
    """Generates an AI concept preview strictly as role=ai_preview via
    an external provider API key. Never eligible for Shutterstock upload."""
    provider = get_configured_provider()
    req = ImageGenerationRequest(
        prompt=args.prompt, negative_prompt=args.negative_prompt,
        aspect_ratio=args.aspect_ratio, style=args.style,
    )
    out_dir = Path(args.out_dir)
    images = provider.generate(req, str(out_dir))
    audit_event(SKILL_NAME, "generation", "ai_preview_generated", {
        "provider": provider.name, "shot_id": args.shot_id, "role": AssetRole.AI_PREVIEW.value,
    })
    for img in images:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=args.shot_id, file_path=img.file_path,
            status="generated",
        ))
    print(json.dumps([dict(img.__dict__, role=AssetRole.AI_PREVIEW.value) for img in images], indent=2))


def cmd_register_preview(args: argparse.Namespace) -> None:
    """Registers an ai_preview image generated by the agent's native tool.
    Strictly role=ai_preview — never eligible for Shutterstock upload."""
    file_path = Path(args.file)
    if not file_path.exists():
        print(json.dumps({"status": "error", "error": f"File not found: {file_path}"}, indent=2))
        sys.exit(1)
    audit_event(SKILL_NAME, "generation", "ai_preview_registered_agent_native", {
        "shot_id": args.shot_id, "image_id": args.image_id, "file": str(file_path),
        "role": AssetRole.AI_PREVIEW.value,
    })
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=str(file_path),
        status="generated",
    ))
    print(json.dumps({
        "status": "registered",
        "provider": "agent_native",
        "role": AssetRole.AI_PREVIEW.value,
        "file": str(file_path),
        "image_id": args.image_id,
    }, indent=2))


def cmd_run_qc(args: argparse.Namespace) -> None:
    semantic_review = json.loads(Path(args.semantic_review_file).read_text(encoding="utf-8"))
    report = build_quality_report(args.file, args.shot_id, semantic_review)
    reports_dir = marketplace_output_dir(MARKETPLACE) / "quality_reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    save_quality_report(report, reports_dir / f"{args.image_id}.json")

    status = "qc_passed" if report.passed else "qc_failed"
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=args.file,
        status=status, rejection_reason="; ".join(report.rejection_reasons) or None,
    ))
    audit_event(SKILL_NAME, "qc", status, {"image_id": args.image_id, "reasons": report.rejection_reasons})
    print(json.dumps(report.__dict__, indent=2))
    if not report.passed:
        sys.exit(2)


def cmd_check_duplicates(args: argparse.Namespace) -> None:
    hashes = json.loads(Path(args.hashes_file).read_text(encoding="utf-8"))
    conflicts = check_near_duplicates(hashes, threshold_bits=args.threshold_bits)
    print(json.dumps({"conflicts": conflicts}, indent=2))
    if conflicts:
        sys.exit(2)


def cmd_process_image(args: argparse.Namespace) -> None:
    out_dir = marketplace_output_dir(MARKETPLACE) / args.collection / "processed"
    result = process_image(args.source, out_dir)
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=result.processed_path,
        status="processed",
    ))
    audit_event(SKILL_NAME, "processing", "image_processed", result.__dict__)
    print(json.dumps(result.__dict__, indent=2))


def cmd_validate_metadata(args: argparse.Namespace) -> None:
    data = json.loads(Path(args.batch_file).read_text(encoding="utf-8"))
    items = [ImageMetadata(**entry) for entry in data["images"]]
    problems: dict[str, list[str]] = {}
    for item in items:
        item_problems = item.validate(min_keywords=MIN_KEYWORDS, max_keywords=MAX_KEYWORDS)
        cats = item.extra.get("categories") or [item.category]
        if not (1 <= len(cats) <= 2):
            item_problems.append(f"Shutterstock requires 1-2 categories (got {len(cats)})")
        for c in cats:
            if normalize_category(c) is None:
                item_problems.append(f"'{c}' is not an official Shutterstock category")
        desc = item.description.strip() or item.title.strip()
        if len(desc) > 200:
            item_problems.append(f"Shutterstock description exceeds 200 chars ({len(desc)})")
        if item_problems:
            problems[item.image_id] = item_problems

    if problems:
        print(json.dumps({"status": "rejected", "problems": problems}, indent=2))
        sys.exit(2)

    out_dir = marketplace_output_dir(MARKETPLACE) / args.collection
    save_metadata_json(items, out_dir / "metadata.json")
    filenames = {item.image_id: item.extra.get("filename", f"{item.image_id}.jpg") for item in items}
    csv_path = out_dir / "metadata_shutterstock.csv"
    save_shutterstock_csv(items, filenames, csv_path)
    for item in items:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=item.image_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=item.shot_id, title=item.description or item.title,
            keywords=item.keywords, status="metadata_ready",
        ))
    audit_event(SKILL_NAME, "metadata", "metadata_validated", {"count": len(items)})
    print(json.dumps({"status": "ok", "count": len(items), "csv": str(csv_path)}, indent=2))


def _load_submission_input(path: str | Path) -> ShutterstockSubmissionInput:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    data.pop("_comment", None)
    role = AssetRole(data.pop("role"))
    return ShutterstockSubmissionInput(role=role, **data)


def cmd_check_compliance(args: argparse.Namespace) -> None:
    sub = _load_submission_input(args.submission_file)
    result = check_submission(sub)
    status = "compliance_passed" if result.eligible_for_submission else "compliance_blocked"
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id,
        status=status,
        rejection_reason="; ".join(result.blocking_reasons) or (None if result.eligible_for_submission else result.allowed_use),
    ))

    report_dir = marketplace_output_dir(MARKETPLACE) / args.collection
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{args.image_id}_compliance_report.json"
    report_path.write_text(json.dumps(result.__dict__, indent=2), encoding="utf-8")

    audit_event(SKILL_NAME, "compliance", status, {
        "image_id": args.image_id,
        "reasons": result.blocking_reasons,
        "warnings": result.warnings,
    })
    print(json.dumps(dict(result.__dict__, report_saved_to=str(report_path)), indent=2))
    if not result.eligible_for_submission:
        sys.exit(2)


def cmd_login(args: argparse.Namespace) -> None:
    from providers.marketplace.shutterstock import ensure_login
    ensure_login(headless=args.headless)
    print(json.dumps({"status": "login_flow_complete"}))


def cmd_upload(args: argparse.Namespace) -> None:
    from providers.marketplace.shutterstock import (
        ShutterstockLoginRequiredError,
        ShutterstockNotEligibleError,
        upload_image,
    )

    sub = _load_submission_input(args.submission_file)
    try:
        result = upload_image(
            sub=sub,
            processed_image_path=args.file,
            model_release_path=args.model_release,
            property_release_path=args.property_release,
            headless=args.headless,
        )
    except ShutterstockNotEligibleError as exc:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=args.shot_id,
            status="skipped_by_policy", rejection_reason=str(exc),
        ))
        print(json.dumps({"status": "blocked_by_policy", "error": str(exc)}, indent=2))
        sys.exit(4)
    except ShutterstockLoginRequiredError as exc:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=args.shot_id,
            status="upload_pending_auth", rejection_reason=str(exc),
        ))
        print(json.dumps({"status": "login_required", "error": str(exc)}, indent=2))
        sys.exit(3)

    status = "uploaded" if result.status == "uploaded" else "upload_failed"
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, status=status,
        marketplace_url=result.portal_url, marketplace_asset_id=result.portal_asset_id,
        rejection_reason=result.error,
    ))
    print(json.dumps(result.__dict__, indent=2))
    if status != "uploaded":
        sys.exit(1)


def cmd_upload_csv(args: argparse.Namespace) -> None:
    from providers.marketplace.shutterstock import ShutterstockLoginRequiredError, upload_csv_metadata
    try:
        result = upload_csv_metadata(args.csv, headless=args.headless)
    except ShutterstockLoginRequiredError as exc:
        print(json.dumps({"status": "login_required", "error": str(exc)}, indent=2))
        sys.exit(3)
    print(json.dumps(result, indent=2))


def cmd_status(args: argparse.Namespace) -> None:
    if args.collection:
        print(json.dumps(tracker.all_records(MARKETPLACE, args.collection), indent=2))
    else:
        print(json.dumps(tracker.summary(MARKETPLACE), indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="generate-shutterstock pipeline CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("score-niches")
    p.add_argument("--input", required=True)
    p.add_argument("--skip-tracked", action="store_true")
    p.add_argument("--enforce-rules", action="store_true")
    p.set_defaults(func=cmd_score_niches)

    p = sub.add_parser("plan-collection")
    p.add_argument("--input", required=True)
    p.add_argument("--min-shots", type=int, default=5)
    p.set_defaults(func=cmd_plan_collection)

    p = sub.add_parser("validate-original")
    p.add_argument("--asset-file", required=True)
    p.set_defaults(func=cmd_validate_original)

    p = sub.add_parser("register-original")
    for arg in ["--file", "--image-id", "--shot-id", "--niche", "--collection"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_register_original)

    p = sub.add_parser("generate-preview")
    for arg in ["--prompt", "--negative-prompt", "--aspect-ratio", "--style", "--out-dir", "--image-id", "--shot-id", "--niche", "--collection"]:
        p.add_argument(arg, required=arg not in ("--negative-prompt", "--style"))
    p.set_defaults(func=cmd_generate_preview, negative_prompt=None, style="photorealistic stock photography")

    p = sub.add_parser("register-preview")
    for arg in ["--file", "--aspect-ratio", "--image-id", "--shot-id", "--niche", "--collection"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_register_preview)

    p = sub.add_parser("run-qc")
    for arg in ["--file", "--shot-id", "--image-id", "--niche", "--collection", "--semantic-review-file"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_run_qc)

    p = sub.add_parser("check-duplicates")
    p.add_argument("--hashes-file", required=True)
    p.add_argument("--threshold-bits", type=int, default=8)
    p.set_defaults(func=cmd_check_duplicates)

    p = sub.add_parser("process-image")
    for arg in ["--source", "--image-id", "--shot-id", "--niche", "--collection"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_process_image)

    p = sub.add_parser("validate-metadata")
    p.add_argument("--batch-file", required=True)
    p.add_argument("--niche", required=True)
    p.add_argument("--collection", required=True)
    p.set_defaults(func=cmd_validate_metadata)

    p = sub.add_parser("check-compliance")
    for arg in ["--submission-file", "--image-id", "--shot-id", "--niche", "--collection"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_check_compliance)

    p = sub.add_parser("login")
    p.add_argument("--headless", action="store_true")
    p.set_defaults(func=cmd_login)

    p = sub.add_parser("upload")
    p.add_argument("--submission-file", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--image-id", required=True)
    p.add_argument("--shot-id", required=True)
    p.add_argument("--niche", required=True)
    p.add_argument("--collection", required=True)
    p.add_argument("--model-release", default=None)
    p.add_argument("--property-release", default=None)
    p.add_argument("--headless", action="store_true")
    p.set_defaults(func=cmd_upload)

    p = sub.add_parser("upload-csv")
    p.add_argument("--csv", required=True)
    p.add_argument("--headless", action="store_true")
    p.set_defaults(func=cmd_upload_csv)

    p = sub.add_parser("status")
    p.add_argument("--collection", default=None)
    p.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
