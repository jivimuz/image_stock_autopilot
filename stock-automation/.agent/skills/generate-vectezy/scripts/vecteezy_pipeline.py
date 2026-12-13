#!/usr/bin/env python3
"""CLI entry points for the /generate_vectezy pipeline.

Deterministic, auditable steps for Workflows A–I:
  status, score-niches, plan-collection, register-original,
  register-generated, generate-image, run-qc, check-duplicates,
  process-image, validate-metadata, check-compliance, login, upload.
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
from core.compliance.vecteezy_rules import (  # noqa: E402
    MAX_KEYWORDS,
    MAX_TITLE_CHARS,
    MIN_KEYWORDS,
    VecteezySubmissionInput,
    check_submission,
)
from core.image_processing.processor import process_image  # noqa: E402
from core.image_quality.qc import build_quality_report, check_near_duplicates  # noqa: E402
from core.metadata.generator import ImageMetadata, save_metadata_json, save_vecteezy_csv  # noqa: E402
from core.niche_research.scorer import (  # noqa: E402
    load_candidates,
    rank_candidates,
    select_top_niche,
    write_ranking_report,
)
from core.submission_tracker import tracker  # noqa: E402
from providers.image_generation.base import ImageGenerationRequest  # noqa: E402
from providers.image_generation.registry import get_configured_provider  # noqa: E402

MARKETPLACE = "vecteezy"
SKILL_NAME = "generate-vectezy"
logger = get_logger("vecteezy_pipeline")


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
        "status": "valid", "niche": collection.niche,
        "shot_count": len(collection.shots), "saved_to": str(dest),
    }, indent=2))


def cmd_register_original(args: argparse.Namespace) -> None:
    file_path = Path(args.file)
    if not file_path.exists():
        print(json.dumps({"status": "error", "error": f"File not found: {file_path}"}, indent=2))
        sys.exit(1)
    audit_event(SKILL_NAME, "intake", "original_asset_registered", {
        "shot_id": args.shot_id, "file": str(file_path),
    })
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=str(file_path),
        status="generated",
    ))
    print(json.dumps({
        "status": "registered", "role": "original_submission",
        "file": str(file_path), "image_id": args.image_id,
    }, indent=2))


def cmd_register_generated(args: argparse.Namespace) -> None:
    file_path = Path(args.file)
    if not file_path.exists():
        print(json.dumps({"status": "error", "error": f"File not found: {file_path}"}, indent=2))
        sys.exit(1)
    audit_event(SKILL_NAME, "generation", "image_registered_agent_native", {
        "shot_id": args.shot_id, "file": str(file_path), "aspect_ratio": args.aspect_ratio,
    })
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=str(file_path),
        status="generated",
    ))
    print(json.dumps({
        "status": "registered", "provider": "agent_native", "file": str(file_path),
        "image_id": args.image_id, "shot_id": args.shot_id,
    }, indent=2))


def cmd_generate_image(args: argparse.Namespace) -> None:
    provider = get_configured_provider()
    req = ImageGenerationRequest(
        prompt=args.prompt,
        negative_prompt=args.negative_prompt,
        aspect_ratio=args.aspect_ratio,
        style=args.style,
    )
    images = provider.generate(req, str(Path(args.out_dir)))
    audit_event(SKILL_NAME, "generation", "image_generated", {
        "provider": provider.name, "shot_id": args.shot_id,
    })
    for img in images:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=args.shot_id, file_path=img.file_path,
            status="generated",
        ))
    print(json.dumps([img.__dict__ for img in images], indent=2))


def cmd_run_qc(args: argparse.Namespace) -> None:
    review = json.loads(Path(args.semantic_review_file).read_text(encoding="utf-8"))
    report = build_quality_report(args.file, args.shot_id, review)
    status = "qc_passed" if report.passed else "qc_failed"
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=args.file,
        status=status, phash=report.technical.phash,
        rejection_reason="; ".join(report.rejection_reasons) or None,
    ))
    audit_event(SKILL_NAME, "qc", status, {
        "image_id": args.image_id, "passed": report.passed,
        "reasons": report.rejection_reasons,
    })
    print(json.dumps(report.to_dict(), indent=2))
    if not report.passed:
        sys.exit(2)


def cmd_check_duplicates(args: argparse.Namespace) -> None:
    hashes = json.loads(Path(args.hashes_file).read_text(encoding="utf-8"))
    conflicts = check_near_duplicates(hashes)
    print(json.dumps({"conflicts": conflicts}, indent=2))
    if conflicts:
        sys.exit(2)


def cmd_process_image(args: argparse.Namespace) -> None:
    out_dir = marketplace_output_dir(MARKETPLACE) / args.niche.replace(" ", "_") / "processed"
    result = process_image(args.source, out_dir)
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=result.output_path,
        status="processed",
    ))
    audit_event(SKILL_NAME, "processing", "image_processed", result.__dict__)
    print(json.dumps(result.__dict__, indent=2))


def cmd_validate_metadata(args: argparse.Namespace) -> None:
    data = json.loads(Path(args.batch_file).read_text(encoding="utf-8"))
    items = [ImageMetadata(**entry) for entry in data["images"]]
    errors: dict[str, list[str]] = {}
    for item in items:
        item_errs = item.validate(min_keywords=MIN_KEYWORDS, max_keywords=MAX_KEYWORDS)
        if len(item.title.strip()) >= MAX_TITLE_CHARS:
            item_errs.append(f"title must be under {MAX_TITLE_CHARS} characters for Vecteezy")
        if item_errs:
            errors[item.image_id] = item_errs
    if errors:
        print(json.dumps({"status": "invalid", "errors": errors}, indent=2))
        sys.exit(2)

    out_dir = marketplace_output_dir(MARKETPLACE) / args.niche.replace(" ", "_")
    save_metadata_json(items, out_dir / "metadata.json")
    filenames = {item.image_id: f"{item.image_id}.jpg" for item in items}
    for entry in data["images"]:
        if "filename" in entry.get("extra", {}):
            filenames[entry["image_id"]] = entry["extra"]["filename"]
    csv_path = out_dir / "metadata_vecteezy.csv"
    save_vecteezy_csv(items, filenames, csv_path)
    audit_event(SKILL_NAME, "metadata", "metadata_validated", {
        "niche": args.niche, "count": len(items), "csv_path": str(csv_path),
    })
    print(json.dumps({
        "status": "ok",
        "count": len(items),
        "json_path": str(out_dir / "metadata.json"),
        "csv_path": str(csv_path),
    }, indent=2))


def cmd_check_compliance(args: argparse.Namespace) -> None:
    data = json.loads(Path(args.submission_file).read_text(encoding="utf-8"))
    data.pop("_comment", None)
    sub = VecteezySubmissionInput(**data)
    res = check_submission(sub)
    out_dir = marketplace_output_dir(MARKETPLACE) / args.niche.replace(" ", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / f"{args.image_id}_compliance_report.json"
    payload = {
        "passed": res.passed,
        "eligible_for_submission": res.passed,
        "blocking_reasons": res.blocking_reasons,
        "warnings": res.warnings,
        "required_flags": res.required_flags,
    }
    report_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id,
        status="compliance_passed" if res.passed else "blocked_by_policy",
        rejection_reason="; ".join(res.blocking_reasons) or None,
    ))
    audit_event(SKILL_NAME, "compliance", "compliance_checked", payload)
    print(json.dumps(payload, indent=2))
    if not res.passed:
        sys.exit(2)


def cmd_login(args: argparse.Namespace) -> None:
    from providers.marketplace.vecteezy import ensure_login
    ensure_login(headless=args.headless)
    print(json.dumps({"status": "authenticated"}, indent=2))


def cmd_upload(args: argparse.Namespace) -> None:
    from providers.marketplace.vecteezy import (
        VecteezyComplianceBlockedError,
        VecteezyLoginRequiredError,
        upload_asset,
    )
    data = json.loads(Path(args.submission_file).read_text(encoding="utf-8"))
    data.pop("_comment", None)
    sub = VecteezySubmissionInput(**data)
    try:
        res = upload_asset(sub, args.file, headless=args.headless, skill=SKILL_NAME)
    except VecteezyComplianceBlockedError as exc:
        print(json.dumps({"status": "blocked_by_policy", "error": str(exc)}, indent=2))
        sys.exit(4)
    except VecteezyLoginRequiredError as exc:
        print(json.dumps({"status": "upload_pending_auth", "error": str(exc)}, indent=2))
        sys.exit(3)

    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.image_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=args.file,
        status=res.status, marketplace_asset_id=res.portal_asset_id,
        marketplace_url=res.portal_url, rejection_reason=res.error,
    ))
    print(json.dumps(res.__dict__, indent=2))
    if res.status != "uploaded":
        sys.exit(1)


def cmd_status(args: argparse.Namespace) -> None:
    if args.collection:
        print(json.dumps(tracker.all_records(MARKETPLACE, args.collection), indent=2))
    else:
        print(json.dumps(tracker.summary(MARKETPLACE), indent=2))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Vecteezy contributor pipeline CLI (/generate_vectezy)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("score-niches")
    s.add_argument("--input", required=True)
    s.add_argument("--skip-tracked", action="store_true")
    s.add_argument("--enforce-rules", action="store_true")
    s.set_defaults(func=cmd_score_niches)

    s = sub.add_parser("plan-collection")
    s.add_argument("--input", required=True)
    s.add_argument("--min-shots", type=int, default=5)
    s.set_defaults(func=cmd_plan_collection)

    s = sub.add_parser("register-original")
    s.add_argument("--file", required=True)
    s.add_argument("--image-id", required=True)
    s.add_argument("--shot-id", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.set_defaults(func=cmd_register_original)

    s = sub.add_parser("register-generated")
    s.add_argument("--file", required=True)
    s.add_argument("--aspect-ratio", default="3:2")
    s.add_argument("--image-id", required=True)
    s.add_argument("--shot-id", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.set_defaults(func=cmd_register_generated)

    s = sub.add_parser("generate-image")
    s.add_argument("--prompt", required=True)
    s.add_argument("--negative-prompt", default="")
    s.add_argument("--aspect-ratio", default="3:2")
    s.add_argument("--style", default="minimalist vector")
    s.add_argument("--out-dir", required=True)
    s.add_argument("--image-id", required=True)
    s.add_argument("--shot-id", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.set_defaults(func=cmd_generate_image)

    s = sub.add_parser("run-qc")
    s.add_argument("--file", required=True)
    s.add_argument("--shot-id", required=True)
    s.add_argument("--image-id", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.add_argument("--semantic-review-file", required=True)
    s.set_defaults(func=cmd_run_qc)

    s = sub.add_parser("check-duplicates")
    s.add_argument("--hashes-file", required=True)
    s.set_defaults(func=cmd_check_duplicates)

    s = sub.add_parser("process-image")
    s.add_argument("--source", required=True)
    s.add_argument("--image-id", required=True)
    s.add_argument("--shot-id", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.set_defaults(func=cmd_process_image)

    s = sub.add_parser("validate-metadata")
    s.add_argument("--batch-file", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.set_defaults(func=cmd_validate_metadata)

    s = sub.add_parser("check-compliance")
    s.add_argument("--submission-file", required=True)
    s.add_argument("--image-id", required=True)
    s.add_argument("--shot-id", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.set_defaults(func=cmd_check_compliance)

    s = sub.add_parser("login")
    s.add_argument("--headless", action="store_true")
    s.set_defaults(func=cmd_login)

    s = sub.add_parser("upload")
    s.add_argument("--submission-file", required=True)
    s.add_argument("--file", required=True)
    s.add_argument("--image-id", required=True)
    s.add_argument("--shot-id", required=True)
    s.add_argument("--niche", required=True)
    s.add_argument("--collection", required=True)
    s.add_argument("--headless", action="store_true")
    s.set_defaults(func=cmd_upload)

    s = sub.add_parser("status")
    s.add_argument("--collection", default=None)
    s.set_defaults(func=cmd_status)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
