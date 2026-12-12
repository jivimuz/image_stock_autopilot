"""Tests the agent-native generation registration path: an agent with its
own image tool (e.g. Nano Banana in Google Antigravity) generates a file
itself and hands it to the pipeline via `register-generated` /
`register-preview`, instead of calling an external provider API. These
run the real CLI as a subprocess, same as a skill would."""
import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
ADOBE_CLI = ROOT / ".claude" / "skills" / "generate-adobe" / "scripts" / "adobe_pipeline.py"
ENVATO_CLI = ROOT / ".claude" / "skills" / "generate-envato" / "scripts" / "envato_pipeline.py"
SHUTTERSTOCK_CLI = ROOT / ".claude" / "skills" / "generate-shutterstock" / "scripts" / "shutterstock_pipeline.py"


def run_cli(cli: Path, *args: str, cwd: Path):
    proc = subprocess.run(
        [sys.executable, str(cli), *args], capture_output=True, text=True, cwd=str(cwd)
    )
    try:
        parsed = json.loads(proc.stdout)
    except json.JSONDecodeError:
        parsed = None
    return proc.returncode, parsed, proc.stdout + proc.stderr


@pytest.fixture
def fake_native_image(tmp_path):
    path = tmp_path / "nano_banana_output.png"
    Image.new("RGB", (2700, 1800)).save(path)
    return path


def test_register_generated_succeeds_for_real_file(tmp_path, fake_native_image):
    code, result, out = run_cli(
        ADOBE_CLI, "register-generated", "--file", str(fake_native_image),
        "--aspect-ratio", "3:2", "--image-id", "native-test-1", "--shot-id", "s1",
        "--niche", "Native Test", "--collection", "Native Test", cwd=tmp_path,
    )
    assert code == 0, out
    assert result["status"] == "registered"
    assert result["provider"] == "agent_native"


def test_register_generated_fails_for_missing_file(tmp_path):
    code, result, out = run_cli(
        ADOBE_CLI, "register-generated", "--file", str(tmp_path / "does_not_exist.png"),
        "--aspect-ratio", "3:2", "--image-id", "native-test-2", "--shot-id", "s1",
        "--niche", "Native Test", "--collection", "Native Test", cwd=tmp_path,
    )
    assert code != 0
    assert result["status"] == "error"


def test_register_preview_succeeds_and_is_queryable(tmp_path, fake_native_image):
    code, result, out = run_cli(
        ENVATO_CLI, "register-preview", "--file", str(fake_native_image),
        "--aspect-ratio", "3:2", "--asset-id", "preview-native-1",
        "--niche", "Native Envato Test", "--collection", "Native Envato Test", cwd=tmp_path,
    )
    assert code == 0, out
    assert result["status"] == "registered"
    assert result["role"] == "ai_preview"

    code, status_result, out = run_cli(
        ENVATO_CLI, "status", "--collection", "Native Envato Test", cwd=tmp_path,
    )
    assert code == 0, out
    assert any(r["image_id"] == "preview-native-1" and r["status"] == "generated" for r in status_result)


def test_shutterstock_register_original_and_preview(tmp_path, fake_native_image):
    code, result, out = run_cli(
        SHUTTERSTOCK_CLI, "register-original", "--file", str(fake_native_image),
        "--image-id", "ss-orig-1", "--shot-id", "s1",
        "--niche", "Shutterstock Test", "--collection", "Shutterstock Test", cwd=tmp_path,
    )
    assert code == 0, out
    assert result["status"] == "registered"
    assert result["role"] == "original_submission"

    code, result, out = run_cli(
        SHUTTERSTOCK_CLI, "register-preview", "--file", str(fake_native_image),
        "--aspect-ratio", "3:2", "--image-id", "ss-prev-1", "--shot-id", "s1",
        "--niche", "Shutterstock Test", "--collection", "Shutterstock Test", cwd=tmp_path,
    )
    assert code == 0, out
    assert result["status"] == "registered"
    assert result["role"] == "ai_preview"
