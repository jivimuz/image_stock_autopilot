#!/usr/bin/env python3
"""End-to-end demo of the /generate_envato pipeline using sample data.

Demonstrates, with the real pipeline code:
  1. The niche scorer correctly REFUSING to auto-select a numerically
     higher-scoring "AI-Generated Lifestyle Stock Photos / Stock
     Photography" candidate, because that category is policy-ineligible.
  2. An AI-generated preview asset being generated [SIMULATED] and QC'd,
     but the eligibility gate confirming it can only ever be
     "internal preview only" — never submitted.
  3. The eligibility gate HARD-BLOCKING an attempt to submit AI-generated
     content as a downloadable Stock Photography item, with exit code 4
     from `upload`, even when every other field in the submission is
     "ideal" (approved author, open category) — to prove the block is
     the AI-content policy itself, not a side issue.
  4. The one path that CAN succeed: a genuinely original, human-created
     asset that passes validate-original and the eligibility gate,
     actually reaching the (demo-skipped, for the same login/MFA reasons
     as the Adobe demo) upload step.

Run: python3 demo/run_demo_envato.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".claude" / "skills" / "generate-envato"
CLI = SKILL_DIR / "scripts" / "envato_pipeline.py"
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
    print("DEMO MODE: AI preview-image generation is simulated (placeholder image).")
    print("Every other step below runs the real, unmodified pipeline code,")
    print("including the eligibility gate that actually blocks submission.\n")

    section("Workflow A — Envato Market Research / Niche Scoring")
    code, data, out = run_cli("score-niches", "--input", str(SAMPLE / "envato_candidates.json"))
    print(out)
    if code != 0 or not data:
        print("DEMO FAILED at score-niches"); return 1
    ranked = data["ranked"]
    stock_photo_entry = next(r for r in ranked if r["category"] == "Stock Photography")
    selected = data["selected"]["name"]
    print(f"-> Raw ranking placed 'Stock Photography' category at rank "
          f"{stock_photo_entry['rank']} with score {stock_photo_entry['weighted_score']} "
          f"(flagged policy_ineligible={stock_photo_entry['policy_ineligible']}).")
    print(f"-> Despite that, the pipeline selected '{selected}' — the "
          f"highest-scoring *eligible* niche — never the ineligible one.")
    assert selected == "Minimalist Social Media Template Packs"
    assert stock_photo_entry["policy_ineligible"] is True

    section("Workflow B — Asset Planning")
    code, data, out = run_cli("plan-assets", "--input", str(SAMPLE / "envato_asset_plan.json"))
    print(out)
    if code != 0:
        print("DEMO FAILED at plan-assets"); return 1

    section("Workflow C — Image Generation [SIMULATED, preview only] + QC")
    preview_dir = ROOT / "output" / "envato" / selected / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    preview_path = preview_dir / "preview-concept-001.png"
    Image.new("RGB", (2048, 2048), color=(190, 200, 210)).save(preview_path)
    print(f"[SIMULATED] generated {preview_path.name} (role=ai_preview)")

    code, report, out = run_cli(
        "run-qc", "--file", str(preview_path), "--shot-id", "preview-concept-001",
        "--asset-id", "preview-concept-001", "--niche", selected, "--collection", selected,
        "--semantic-review-file", str(SAMPLE / "semantic_review_pass.json"),
    )
    print(f"Preview QC passed={report['passed'] if report else out}")

    section("Workflow D — Original Asset Validation")
    code, result, out = run_cli("validate-original", "--asset-file", str(SAMPLE / "envato_original_asset.json"))
    print(out)
    if code != 0:
        print("DEMO FAILED at validate-original"); return 1

    section("Workflow E — Metadata")
    code, result, out = run_cli(
        "validate-metadata", "--batch-file", str(SAMPLE / "envato_metadata_batch.json"),
        "--niche", selected, "--collection", selected,
    )
    print(out)
    if code != 0:
        print("DEMO FAILED at validate-metadata"); return 1

    section("Workflow F (1/2) — Eligibility Gate correctly BLOCKS AI content as a downloadable item")
    code, result, out = run_cli(
        "check-eligibility", "--submission-file", str(SAMPLE / "envato_submission_ai_blocked.json"),
        "--asset-id", "ai-as-downloadable-demo", "--niche", "AI-Generated Lifestyle Stock Photos",
        "--collection", "AI-Generated Lifestyle Stock Photos",
    )
    print(out)
    assert code == 2 and result and result["eligible_for_submission"] is False
    print("-> Correctly BLOCKED, even with an 'ideal' approved-author account, "
          "because AI-generated content can never be the downloadable product here.")

    print("\nNow proving the `upload` command itself refuses, independent of check-eligibility:")
    code, result, out = run_cli(
        "upload", "--submission-file", str(SAMPLE / "envato_submission_ai_blocked.json"),
        "--file", str(preview_path), "--title", "x", "--description", "y", "--tags", "a,b",
        "--asset-id", "ai-as-downloadable-demo-2", "--niche", "AI-Generated Lifestyle Stock Photos",
        "--collection", "AI-Generated Lifestyle Stock Photos",
    )
    print(out)
    assert code == 4, f"Expected exit code 4 (blocked_by_policy), got {code}"
    print("-> `upload` exited 4 (blocked_by_policy) WITHOUT ever opening a browser.")

    section("Workflow F (2/2) — Eligibility Gate PASSES a genuinely original, eligible asset")
    code, result, out = run_cli(
        "check-eligibility", "--submission-file", str(SAMPLE / "envato_submission_original_eligible.json"),
        "--asset-id", "original-photo-001", "--niche", selected, "--collection", selected,
    )
    print(out)
    assert code == 0 and result and result["eligible_for_submission"] is True
    print("-> Correctly PASSED: original human-created content, verified rights, "
          "approved author, open category.")

    print(
        "\nUpload for this eligible asset is intentionally skipped in this demo "
        "for the same reason as the Adobe demo: it requires Playwright with an "
        "authenticated author.envato.com browser session (manual login/MFA). "
        "In a real run with real credentials, the skill would call:\n"
        "  python3 scripts/envato_pipeline.py upload --submission-file ... "
        "--file ... --title ... --description ... --tags ..."
    )

    section("Submission Tracking (final state)")
    code, result, out = run_cli("status")
    print(out)

    print("\nDEMO COMPLETE — see output/envato/ and reports/submissions_envato.sqlite3")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
