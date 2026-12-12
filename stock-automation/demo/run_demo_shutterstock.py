#!/usr/bin/env python3
"""End-to-end demo of the /generate_shutterstock pipeline using sample data.

Demonstrates, with the real pipeline code:
  1. Niche scoring & collection planning.
  2. Registering a sample original photograph [SIMULATED local JPEG],
     running QC, JPEG/sRGB processing, and Shutterstock SEO metadata +
     UTF-8 bulk CSV generation.
  3. The Shutterstock compliance gate HARD-BLOCKING any attempt to submit
     third-party AI-generated imagery (`check-compliance` exit 2, and
     `upload` exit 4 WITHOUT opening a browser).
  4. A genuinely original, human-created asset passing `check-compliance`
     and reaching the (demo-skipped, requires manual submit.shutterstock.com
     login/MFA) upload step.

Run: python3 demo/run_demo_shutterstock.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".claude" / "skills" / "generate-shutterstock"
CLI = SKILL_DIR / "scripts" / "shutterstock_pipeline.py"
SAMPLE = Path(__file__).resolve().parent / "sample_data"

sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402


def run_cli(*args: str) -> tuple[int, dict | list | None, str]:
    proc = subprocess.run(
        [sys.executable, str(CLI), *args], capture_output=True, text=True, cwd=str(ROOT)
    )
    try:
        parsed = json.loads(proc.stdout)
    except json.JSONDecodeError:
        parsed = None
    return proc.returncode, parsed, proc.stdout + proc.stderr


def section(title: str) -> None:
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


def main() -> int:
    print("DEMO MODE: sample original photo is a locally synthesized placeholder.")
    print("Every downstream step runs the real, unmodified Shutterstock pipeline.\n")

    section("Workflow A — Market Research / Niche Scoring")
    code, data, out = run_cli("score-niches", "--input", str(SAMPLE / "adobe_candidates.json"))
    print(out)
    if code != 0 or not data:
        print("DEMO FAILED at score-niches")
        return 1
    selected = data["selected"]["name"]

    section("Workflow B — Collection Strategy")
    code, data, out = run_cli("plan-collection", "--input", str(SAMPLE / "adobe_collection_plan.json"))
    print(out)
    if code != 0:
        print("DEMO FAILED at plan-collection")
        return 1

    section("Workflow C — Validate & Register Original Asset [SIMULATED file]")
    code, res, out = run_cli("validate-original", "--asset-file", str(SAMPLE / "shutterstock_original_asset.json"))
    print(out)
    if code != 0:
        print("DEMO FAILED at validate-original")
        return 1

    intake_dir = ROOT / "output" / "shutterstock" / selected / "originals"
    intake_dir.mkdir(parents=True, exist_ok=True)
    orig_path = intake_dir / "ss-original-001.png"
    Image.new("RGB", (3000, 2000), color=(205, 212, 220)).save(orig_path)

    code, res, out = run_cli(
        "register-original", "--file", str(orig_path),
        "--image-id", "ss-original-001", "--shot-id", "ss-original-001",
        "--niche", selected, "--collection", selected,
    )
    print(out)
    if code != 0:
        print("DEMO FAILED at register-original")
        return 1

    section("Workflow D & E — QC + JPEG/sRGB Processing")
    code, qc, out = run_cli(
        "run-qc", "--file", str(orig_path), "--shot-id", "ss-original-001",
        "--image-id", "ss-original-001", "--niche", selected, "--collection", selected,
        "--semantic-review-file", str(SAMPLE / "semantic_review_pass.json"),
    )
    print(f"QC passed={qc['passed'] if qc else out}")
    if code != 0:
        print("DEMO FAILED at run-qc")
        return 1

    code, proc, out = run_cli(
        "process-image", "--source", str(orig_path),
        "--image-id", "ss-original-001", "--shot-id", "ss-original-001",
        "--niche", selected, "--collection", selected,
    )
    print(out)
    if code != 0 or not proc:
        print("DEMO FAILED at process-image")
        return 1

    section("Workflow F — Shutterstock SEO Metadata & Bulk CSV")
    code, meta, out = run_cli(
        "validate-metadata", "--batch-file", str(SAMPLE / "shutterstock_metadata_batch.json"),
        "--niche", selected, "--collection", selected,
    )
    print(out)
    if code != 0:
        print("DEMO FAILED at validate-metadata")
        return 1

    section("Workflow G (1/2) — Compliance Gate HARD-BLOCKS third-party AI content")
    code, res, out = run_cli(
        "check-compliance", "--submission-file", str(SAMPLE / "shutterstock_submission_ai_blocked.json"),
        "--image-id", "ss-ai-blocked-demo", "--shot-id", "ss-ai-blocked-demo",
        "--niche", selected, "--collection", selected,
    )
    print(out)
    assert code == 2 and res and res["eligible_for_submission"] is False

    code, res, out = run_cli(
        "upload", "--submission-file", str(SAMPLE / "shutterstock_submission_ai_blocked.json"),
        "--file", proc["processed_path"],
        "--image-id", "ss-ai-blocked-demo-2", "--shot-id", "ss-ai-blocked-demo-2",
        "--niche", selected, "--collection", selected,
    )
    print(out)
    assert code == 4, f"Expected exit code 4 (blocked_by_policy), got {code}"
    print("-> `upload` exited 4 (blocked_by_policy) WITHOUT ever opening a browser.")

    section("Workflow G (2/2) — Compliance Gate PASSES original human-created asset")
    code, res, out = run_cli(
        "check-compliance", "--submission-file", str(SAMPLE / "shutterstock_submission_original_eligible.json"),
        "--image-id", "ss-original-001", "--shot-id", "ss-original-001",
        "--niche", selected, "--collection", selected,
    )
    print(out)
    assert code == 0 and res and res["eligible_for_submission"] is True

    print(
        "\nUpload for this eligible original asset is skipped in demo mode because "
        "it requires Playwright with an authenticated submit.shutterstock.com session "
        "(manual login/MFA). In a real run, the skill calls:\n"
        "  python3 scripts/shutterstock_pipeline.py login\n"
        "  python3 scripts/shutterstock_pipeline.py upload --submission-file ... --file ..."
    )

    section("Workflow I — Submission Tracking (final state)")
    code, res, out = run_cli("status")
    print(out)

    print("\nDEMO COMPLETE — see output/shutterstock/ and reports/submissions_shutterstock.sqlite3")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
