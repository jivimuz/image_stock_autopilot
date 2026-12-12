#!/usr/bin/env python3
"""CLI entry points for the /generate_envato pipeline.

Mirrors the structure of generate-adobe's pipeline CLI, but centered on
the eligibility gate in core/compliance/envato_rules.py: AI-generated
images may only ever be produced here with role=ai_preview (internal
market-research/creative-direction use), never as the downloadable
product (see that module's docstring for the sourced policy reasons).
The `upload` subcommand enforces this itself and cannot be bypassed by
a flag — if the gate blocks, it writes a compliance report and exits
non-zero instead of attempting any submission.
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

from core.common.logging_utils import audit_event, get_logger  # noqa: E402
from core.common.paths import marketplace_output_dir  # noqa: E402
from core.compliance.envato_rules import (  # noqa: E402
    AssetRole,
    AssetSubmissionInput,
    AuthorAccountStatus,
    STOCK_PHOTOGRAPHY_EXCLUDED_FROM_REOPENING,
    check_eligibility,
)
from core.image_processing.processor import process_image  # noqa: E402
from core.image_quality.qc import build_quality_report, save_quality_report  # noqa: E402
from core.metadata.generator import ImageMetadata, save_envato_csv, save_metadata_json  # noqa: E402
from core.niche_research.scorer import load_candidates, rank_candidates, select_top_niche, write_ranking_report  # noqa: E402
from core.submission_tracker import tracker  # noqa: E402
from providers.image_generation.base import ImageGenerationRequest  # noqa: E402
from providers.image_generation.registry import get_configured_provider  # noqa: E402

MARKETPLACE = "envato"
logger = get_logger("envato_pipeline")


def cmd_score_niches(args: argparse.Namespace) -> None:
    """Ranks candidates on pure commercial merit (same rubric as
    generate-adobe), but — unlike generate-adobe — a candidate whose
    category is already known to be policy-ineligible (currently: Stock
    Photography, excluded from Envato's author-reopening plans; see
    core/compliance/envato_rules.py) is never auto-selected, no matter
    how attractive its raw score looks. It still appears in the printed
    ranking, flagged, so the user can see the pipeline considered and
    correctly rejected it."""
    candidates = load_candidates(args.input)
    excluded = tracker.niches_already_produced(MARKETPLACE) if args.skip_tracked else set()
    ranked = rank_candidates(candidates, marketplace=MARKETPLACE)

    ineligible_categories = {"stock photography", "photos"} if STOCK_PHOTOGRAPHY_EXCLUDED_FROM_REOPENING else set()
    for entry in ranked:
        non_vector = bool(entry.get("asset_type")) and entry["asset_type"].strip().lower() != "vector"
        entry["policy_ineligible"] = (
            entry["category"].strip().lower() in ineligible_categories or non_vector
        )
        if entry["policy_ineligible"]:
            excluded = excluded | {entry["name"]}

    out_dir = marketplace_output_dir(MARKETPLACE)
    write_ranking_report(ranked, out_dir / "niche_ranking.json")
    top = select_top_niche(
        candidates, exclude=excluded, marketplace=MARKETPLACE, enforce_rules=args.enforce_rules
    )
    audit_event("generate-envato", "research", "niche_selected", {"niche": top["name"], "score": top["weighted_score"]})
    print(json.dumps({"ranked": ranked, "selected": top}, indent=2))


def cmd_plan_assets(args: argparse.Namespace) -> None:
    """Classifies a drafted asset plan into AI_PREVIEW / ORIGINAL_DOWNLOADABLE
    / RESEARCH_REFERENCE and flags any asset that mislabels AI-generated
    content as original."""
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    problems = []
    classified = []
    for asset in data["assets"]:
        role = asset["role"]
        if role == AssetRole.ORIGINAL_DOWNLOADABLE.value and asset.get("is_ai_generated"):
            problems.append(
                f"Asset '{asset.get('asset_id')}' is marked is_ai_generated=true but "
                "role=original_downloadable — AI-generated content can never be "
                "classified as original photography. Reclassify as ai_preview."
            )
        classified.append(asset)

    out_dir = marketplace_output_dir(MARKETPLACE) / data["niche"].replace(" ", "_")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "asset_plan.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    audit_event("generate-envato", "planning", "asset_plan_classified", {
        "niche": data["niche"], "asset_count": len(classified), "problems": problems,
    })
    print(json.dumps({"status": "rejected" if problems else "ok", "problems": problems, "assets": classified}, indent=2))
    if problems:
        sys.exit(2)


def cmd_generate_preview(args: argparse.Namespace) -> None:
    """Generates an AI image strictly as role=ai_preview, via an external
    provider API key. The pipeline never offers a path from here to
    ORIGINAL_DOWNLOADABLE — that role is only reachable via
    `validate-original` on user-supplied material. Use `register-preview`
    instead when the agent running this skill has its own native
    image-generation capability (e.g. Nano Banana in Google Antigravity)
    — no API key needed there."""
    provider = get_configured_provider()
    req = ImageGenerationRequest(
        prompt=args.prompt, negative_prompt=args.negative_prompt,
        aspect_ratio=args.aspect_ratio, style=args.style,
    )
    out_dir = Path(args.out_dir)
    images = provider.generate(req, str(out_dir))
    audit_event("generate-envato", "generation", "ai_preview_generated", {
        "provider": provider.name, "asset_id": args.asset_id, "role": "ai_preview",
    })
    for img in images:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=args.asset_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=args.asset_id, file_path=img.file_path,
            status="generated",
        ))
    print(json.dumps([dict(img.__dict__, role="ai_preview") for img in images], indent=2))


def cmd_register_preview(args: argparse.Namespace) -> None:
    """Registers an ai_preview image the AGENT ITSELF generated with its
    own native image-generation tool, instead of calling an external
    provider through `generate-preview`. Needs no API key. Still strictly
    role=ai_preview — this command never makes an asset eligible for
    submission; see core/compliance/envato_rules.py."""
    file_path = Path(args.file)
    if not file_path.exists():
        print(json.dumps({"status": "error", "error": f"File not found: {file_path}"}, indent=2))
        sys.exit(1)
    audit_event("generate-envato", "generation", "ai_preview_registered_agent_native", {
        "asset_id": args.asset_id, "file": str(file_path), "role": "ai_preview",
    })
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.asset_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.asset_id, file_path=str(file_path),
        status="generated",
    ))
    print(json.dumps({
        "status": "registered", "provider": "agent_native", "role": "ai_preview",
        "file": str(file_path), "asset_id": args.asset_id,
    }, indent=2))


def cmd_run_qc(args: argparse.Namespace) -> None:
    semantic_review = json.loads(Path(args.semantic_review_file).read_text(encoding="utf-8"))
    report = build_quality_report(args.file, args.shot_id, semantic_review)
    reports_dir = marketplace_output_dir(MARKETPLACE) / "quality_reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    save_quality_report(report, reports_dir / f"{args.asset_id}.json")
    status = "qc_passed" if report.passed else "qc_failed"
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.asset_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.shot_id, file_path=args.file,
        status=status, rejection_reason="; ".join(report.rejection_reasons) or None,
    ))
    print(json.dumps(report.__dict__, indent=2))
    if not report.passed:
        sys.exit(2)


def cmd_validate_original(args: argparse.Namespace) -> None:
    """Validates user-supplied original photography/material against
    ownership, rights, releases and technical requirements before it may
    ever be classified ORIGINAL_DOWNLOADABLE."""
    data = json.loads(Path(args.asset_file).read_text(encoding="utf-8"))
    required = ["ownership_confirmed", "commercial_rights_confirmed", "technical_requirements_met"]
    missing = [f for f in required if not data.get(f)]
    result = {"asset_id": data.get("asset_id"), "eligible_as_original": not missing, "missing": missing}
    audit_event("generate-envato", "validation", "original_asset_validated", result)
    print(json.dumps(result, indent=2))
    if missing:
        sys.exit(2)


def cmd_validate_metadata(args: argparse.Namespace) -> None:
    data = json.loads(Path(args.batch_file).read_text(encoding="utf-8"))
    items = [ImageMetadata(**entry) for entry in data["images"]]
    problems = {item.image_id: item.validate() for item in items}
    problems = {k: v for k, v in problems.items() if v}
    if problems:
        print(json.dumps({"status": "rejected", "problems": problems}, indent=2))
        sys.exit(2)

    out_dir = marketplace_output_dir(MARKETPLACE) / args.collection
    save_metadata_json(items, out_dir / "metadata.json")
    save_envato_csv(items, out_dir / "metadata_envato.csv")
    for item in items:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=item.image_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=item.shot_id, title=item.title,
            keywords=item.keywords, status="metadata_ready",
        ))
    audit_event("generate-envato", "metadata", "metadata_validated", {"count": len(items)})
    print(json.dumps({"status": "ok", "count": len(items), "csv": str(out_dir / "metadata_envato.csv")}, indent=2))


def cmd_check_eligibility(args: argparse.Namespace) -> None:
    data = json.loads(Path(args.submission_file).read_text(encoding="utf-8"))
    author_status = AuthorAccountStatus(**data.pop("author_status"))
    sub = AssetSubmissionInput(role=AssetRole(data.pop("role")), author_status=author_status, **data)
    result = check_eligibility(sub)

    status = "compliance_passed" if result.eligible_for_submission else "compliance_blocked"
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.asset_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.asset_id,
        status=status, rejection_reason="; ".join(result.blocking_reasons) or None,
    ))

    report_dir = marketplace_output_dir(MARKETPLACE) / args.collection
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"{args.asset_id}_compliance_report.json"
    report_path.write_text(json.dumps(result.__dict__, indent=2), encoding="utf-8")

    audit_event("generate-envato", "eligibility", status, result.__dict__)
    print(json.dumps(dict(result.__dict__, report_saved_to=str(report_path)), indent=2))
    if not result.eligible_for_submission:
        sys.exit(2)


def cmd_upload(args: argparse.Namespace) -> None:
    from providers.marketplace.envato import EnvatoNotEligibleError, upload_original_asset

    data = json.loads(Path(args.submission_file).read_text(encoding="utf-8"))
    author_status = AuthorAccountStatus(**data.pop("author_status"))
    sub = AssetSubmissionInput(role=AssetRole(data.pop("role")), author_status=author_status, **data)

    try:
        result = upload_original_asset(
            sub=sub, file_path=args.file, title=args.title,
            description=args.description, tags=args.tags.split(","),
            headless=args.headless,
        )
    except EnvatoNotEligibleError as exc:
        tracker.upsert(tracker.SubmissionRecord(
            image_id=args.asset_id, marketplace=MARKETPLACE, niche=args.niche,
            collection=args.collection, shot_id=args.asset_id,
            status="skipped_by_policy", rejection_reason=str(exc),
        ))
        print(json.dumps({"status": "blocked_by_policy", "error": str(exc)}, indent=2))
        sys.exit(4)

    status = "uploaded" if result.status == "uploaded" else "upload_failed"
    tracker.upsert(tracker.SubmissionRecord(
        image_id=args.asset_id, marketplace=MARKETPLACE, niche=args.niche,
        collection=args.collection, shot_id=args.asset_id, status=status,
        marketplace_url=result.item_url, marketplace_asset_id=result.item_id,
        rejection_reason=result.error,
    ))
    print(json.dumps(result.__dict__, indent=2))
    if status != "uploaded":
        sys.exit(1)


def cmd_status(args: argparse.Namespace) -> None:
    if args.collection:
        print(json.dumps(tracker.all_records(MARKETPLACE, args.collection), indent=2))
    else:
        print(json.dumps(tracker.summary(MARKETPLACE), indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="generate-envato pipeline CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("score-niches"); p.add_argument("--input", required=True); p.add_argument("--skip-tracked", action="store_true"); p.add_argument("--enforce-rules", action="store_true"); p.set_defaults(func=cmd_score_niches)

    p = sub.add_parser("plan-assets"); p.add_argument("--input", required=True); p.set_defaults(func=cmd_plan_assets)

    p = sub.add_parser("generate-preview")
    for arg in ["--prompt", "--negative-prompt", "--aspect-ratio", "--style", "--out-dir", "--asset-id", "--niche", "--collection"]:
        p.add_argument(arg, required=arg not in ("--negative-prompt", "--style"))
    p.set_defaults(func=cmd_generate_preview, negative_prompt=None, style="photorealistic stock photography")

    p = sub.add_parser("register-preview")
    for arg in ["--file", "--aspect-ratio", "--asset-id", "--niche", "--collection"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_register_preview)

    p = sub.add_parser("run-qc")
    for arg in ["--file", "--shot-id", "--asset-id", "--niche", "--collection", "--semantic-review-file"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_run_qc)

    p = sub.add_parser("validate-original"); p.add_argument("--asset-file", required=True); p.set_defaults(func=cmd_validate_original)

    p = sub.add_parser("validate-metadata"); p.add_argument("--batch-file", required=True); p.add_argument("--niche", required=True); p.add_argument("--collection", required=True); p.set_defaults(func=cmd_validate_metadata)

    p = sub.add_parser("check-eligibility")
    for arg in ["--submission-file", "--asset-id", "--niche", "--collection"]:
        p.add_argument(arg, required=True)
    p.set_defaults(func=cmd_check_eligibility)

    p = sub.add_parser("upload")
    p.add_argument("--submission-file", required=True); p.add_argument("--file", required=True)
    p.add_argument("--title", required=True); p.add_argument("--description", required=True)
    p.add_argument("--tags", required=True); p.add_argument("--asset-id", required=True)
    p.add_argument("--niche", required=True); p.add_argument("--collection", required=True)
    p.add_argument("--headless", action="store_true")
    p.set_defaults(func=cmd_upload)

    p = sub.add_parser("status"); p.add_argument("--collection", default=None); p.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
