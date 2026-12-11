#!/usr/bin/env python3
"""End-to-end demo of the /generate_adobe pipeline using sample data and a
SIMULATED image generation step (no API key required).

This drives the exact same CLI (`.claude/skills/generate-adobe/scripts/
adobe_pipeline.py`) the real skill uses for every step except image
generation, which it replaces with a locally-synthesized placeholder
image (clearly labeled below) so the demo runs with zero external API
keys or network access. Everything downstream of that — QC, processing,
metadata validation, compliance checks, tracking — is the real,
unmodified pipeline code running against that placeholder image.

Run: python3 demo/run_demo_adobe.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / ".claude" / "skills" / "generate-adobe"
CLI = SKILL_DIR / "scripts" / "adobe_pipeline.py"
SAMPLE = Path(__file__).resolve().parent / "sample_data"
DEMO_OUT = ROOT / "output" / "adobe" / "Modern Remote Work" / "generated"

sys.path.insert(0, str(ROOT))
from PIL import Image  # noqa: E402

ASPECT_PIXELS = {"3:2": (2700, 1800), "16:9": (2880, 1620), "4:5": (1800, 2250), "1:1": (2100, 2100)}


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


def simulate_generation(shot_id: str, aspect_ratio: str) -> Path:
    """[SIMULATED IMAGE GENERATION] — stands in for a real call to
    providers/image_generation/{openai,google}_provider.py, which require
    OPENAI_API_KEY / GOOGLE_API_KEY. Produces a plain placeholder image at
    a realistic stock-photo resolution so every downstream technical check
    (resolution, format conversion, file size) runs against real pixel
    data, not a mock object."""
    DEMO_OUT.mkdir(parents=True, exist_ok=True)
    w, h = ASPECT_PIXELS.get(aspect_ratio, (2400, 1600))
    img = Image.new("RGB", (w, h), color=(210, 200, 185))
    path = DEMO_OUT / f"{shot_id}.png"
    img.save(path)
    return path


def main() -> int:
    print("DEMO MODE: image generation is simulated (placeholder images).")
    print("Every other step below runs the real, unmodified pipeline code.\n")

    section("Workflow A — Market Research / Niche Scoring")
    code, data, out = run_cli("score-niches", "--input", str(SAMPLE / "adobe_candidates.json"))
    print(out)
    if code != 0 or not data:
        print("DEMO FAILED at score-niches"); return 1
    selected_niche = data["selected"]["name"]
    assert selected_niche == "Modern Remote Work", (
        f"Expected the scorer to prefer 'Modern Remote Work' over the deliberately "
        f"weaker, oversaturated candidate — got '{selected_niche}'"
    )
    print(f"-> Correctly selected '{selected_niche}' over the oversaturated, "
          f"low-differentiation decoy candidate.")

    section("Workflow B — Collection Strategy")
    code, data, out = run_cli("plan-collection", "--input", str(SAMPLE / "adobe_collection_plan.json"))
    print(out)
    if code != 0:
        print("DEMO FAILED at plan-collection"); return 1

    plan = json.loads((SAMPLE / "adobe_collection_plan.json").read_text())
    shots = plan["shots"]

    section("Workflow C — Image Generation [SIMULATED] + Workflow D — Quality Control")
    passed_shots = []
    for shot in shots:
        shot_id = shot["shot_id"]
        ratio = shot["aspect_ratios"][0]
        image_id = f"{shot_id}-{ratio.replace(':', '_')}"
        gen_path = simulate_generation(shot_id, ratio)
        print(f"[SIMULATED] generated {gen_path.name} ({ratio}) for shot '{shot_id}'")

        if shot_id == "remote-work-001":
            # Demonstrate a real QC failure + regeneration cycle.
            print("  -> running QC with a deliberately bad semantic review (six-fingered hand)...")
            code, report, out = run_cli(
                "run-qc", "--file", str(gen_path), "--shot-id", shot_id, "--image-id", image_id,
                "--niche", selected_niche, "--collection", selected_niche,
                "--semantic-review-file", str(SAMPLE / "semantic_review_fail_hands.json"),
            )
            print(f"  QC result: passed={report['passed'] if report else None}, "
                  f"reasons={report['rejection_reasons'] if report else out}")
            assert code == 2 and report and not report["passed"], "Expected QC to reject the bad hand"
            print("  -> QC correctly REJECTED the image. Simulating a regenerate-with-improved-prompt retry...")
            gen_path = simulate_generation(shot_id, ratio)  # "regenerated"

        code, report, out = run_cli(
            "run-qc", "--file", str(gen_path), "--shot-id", shot_id, "--image-id", image_id,
            "--niche", selected_niche, "--collection", selected_niche,
            "--semantic-review-file", str(SAMPLE / "semantic_review_pass.json"),
        )
        ok = code == 0 and report and report["passed"]
        print(f"  Final QC: passed={ok}")
        if not ok:
            print(out); continue
        passed_shots.append((shot, image_id, gen_path))

    section("Workflow E — Image Processing")
    processed_technical: dict[str, dict] = {}
    for shot, image_id, gen_path in passed_shots:
        code, result, out = run_cli(
            "process-image", "--source", str(gen_path), "--image-id", image_id,
            "--shot-id", shot["shot_id"], "--niche", selected_niche, "--collection", selected_niche,
        )
        print(f"Processed {image_id}: {result['format']}/{result['color_profile']}, "
              f"{result['megapixels']}MP, {result['file_size_mb']}MB" if result else out)
        if code != 0:
            print("DEMO FAILED at process-image"); return 1
        processed_technical[image_id] = result

    section("Workflow F — SEO Metadata")
    code, result, out = run_cli(
        "validate-metadata", "--batch-file", str(SAMPLE / "adobe_metadata_batch.json"),
        "--niche", selected_niche, "--collection", selected_niche,
    )
    print(out)
    if code != 0:
        print("DEMO FAILED at validate-metadata"); return 1

    section("Workflow G — Adobe Stock Compliance")
    metadata = json.loads((SAMPLE / "adobe_metadata_batch.json").read_text())["images"]
    for shot, image_id, _ in passed_shots:
        meta = next(m for m in metadata if m["image_id"] == image_id)
        submission = {
            "title": meta["title"], "keywords": meta["keywords"], "category": meta["category"],
            "is_generative_ai": True, "depicts_identifiable_person": False, "people_are_fictional": True,
            "has_model_release": False, "depicts_recognizable_property": False, "property_is_fictional": True,
            "has_property_release": False, "generation_provider": "openai",
            "generation_tool_commercial_rights_confirmed": True,
            "technical": {
                "megapixels": processed_technical[image_id]["megapixels"],
                "file_size_mb": processed_technical[image_id]["file_size_mb"],
                "format": processed_technical[image_id]["format"],
                "color_profile": processed_technical[image_id]["color_profile"],
            },
        }
        sub_path = ROOT / "output" / "adobe" / selected_niche / f"{image_id}_submission.json"
        sub_path.write_text(json.dumps(submission, indent=2))
        code, result, out = run_cli(
            "check-compliance", "--submission-file", str(sub_path), "--image-id", image_id,
            "--shot-id", shot["shot_id"], "--niche", selected_niche, "--collection", selected_niche,
        )
        print(f"{image_id}: compliance passed={result['passed'] if result else None}")
        if code != 0:
            print(out)

    section("Workflow H — Automatic Upload [SKIPPED IN DEMO]")
    print(
        "Upload is intentionally skipped in this demo: it requires Playwright "
        "with an authenticated Adobe Stock browser session (manual login/MFA), "
        "which this sandboxed demo cannot and should not attempt to simulate. "
        "In a real run, the skill would call:\n"
        "  python3 scripts/adobe_pipeline.py login\n"
        "  python3 scripts/adobe_pipeline.py upload --file ... --title ... ...\n"
        "See providers/marketplace/adobe_stock.py — that code is real and "
        "unmocked; it just has nothing to authenticate against here."
    )

    section("Workflow I — Submission Tracking (final state)")
    code, result, out = run_cli("status", "--collection", selected_niche)
    print(out)

    print("\nDEMO COMPLETE — see output/adobe/ and reports/submissions_adobe.sqlite3")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
