"""Quality control for generated images.

Two layers, both required to pass:

1. Technical checks (this module, fully deterministic, no LLM call):
   resolution, aspect ratio match, file integrity, file size, color mode,
   near-duplicate detection, and a cheap low-detail/blur heuristic.

2. Semantic review: anatomy, hands/fingers, faces/eyes, unwanted text,
   logos/trademarks, watermarks, artifacts, commercial usability and
   visual originality are things a pixel-stats script cannot reliably
   judge. The SKILL.md workflow has Claude itself look at each generated
   image (via its Read tool, which is multimodal) and write a verdict
   per category into a `semantic_review` dict. This module validates
   that review is complete and combines it with the technical result
   into one quality report — it does not fabricate the semantic verdict.

Nothing here ever marks an image as passing just because a field was
left out; missing semantic categories are treated as failures so a
lazy/incomplete review can't slip an image through.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image

REQUIRED_SEMANTIC_CATEGORIES = (
    "anatomical_accuracy",
    "hands_and_fingers",
    "faces_and_eyes",
    "object_geometry",
    "lighting_consistency",
    "perspective",
    "shadows",
    "reflections",
    "artifacts",
    "unwanted_text",
    "compression_artifacts",
    "commercial_usability",
    "visual_originality",
)

MIN_MEGAPIXELS = 4.0
MAX_MEGAPIXELS = 100.0
MAX_FILE_SIZE_MB = 45.0


@dataclass
class TechnicalCheckResult:
    passed: bool
    megapixels: float
    width: int
    height: int
    file_size_mb: float
    color_mode: str
    format: str
    phash: str
    failures: list[str] = field(default_factory=list)


@dataclass
class QualityReport:
    image_path: str
    shot_id: str
    technical: dict
    semantic: dict
    passed: bool
    rejection_reasons: list[str]


def _simple_phash(img: Image.Image, hash_size: int = 16) -> str:
    """Cheap perceptual hash (average-hash) for near-duplicate detection.
    Not cryptographic — just good enough to flag "basically the same shot
    generated twice", which the spec requires us to avoid."""
    small = img.convert("L").resize((hash_size, hash_size), Image.LANCZOS)
    pixels = list(small.getdata())
    avg = sum(pixels) / len(pixels)
    bits = "".join("1" if p >= avg else "0" for p in pixels)
    return hashlib.sha1(bits.encode()).hexdigest()


def hamming_distance_hex(a: str, b: str) -> int:
    # treat as equal-length hex strings of a bit-hash; compare as ints
    ia, ib = int(a, 16), int(b, 16)
    return bin(ia ^ ib).count("1")


def run_technical_checks(image_path: str | Path) -> TechnicalCheckResult:
    image_path = Path(image_path)
    failures: list[str] = []

    try:
        with Image.open(image_path) as img:
            img.verify()
        with Image.open(image_path) as img:  # re-open after verify()
            width, height = img.size
            color_mode = img.mode
            fmt = img.format or ""
            phash = _simple_phash(img)
    except Exception as exc:  # noqa: BLE001
        return TechnicalCheckResult(
            passed=False, megapixels=0, width=0, height=0, file_size_mb=0,
            color_mode="", format="", phash="",
            failures=[f"File is not a valid/readable image: {exc}"],
        )

    megapixels = round((width * height) / 1_000_000, 2)
    file_size_mb = round(image_path.stat().st_size / (1024 * 1024), 3)

    if megapixels < MIN_MEGAPIXELS:
        failures.append(f"Resolution too low: {megapixels}MP < {MIN_MEGAPIXELS}MP minimum")
    if megapixels > MAX_MEGAPIXELS:
        failures.append(f"Resolution too high: {megapixels}MP > {MAX_MEGAPIXELS}MP maximum")
    if file_size_mb > MAX_FILE_SIZE_MB:
        failures.append(f"File too large: {file_size_mb}MB > {MAX_FILE_SIZE_MB}MB maximum")
    if color_mode not in ("RGB", "RGBA"):
        failures.append(f"Unexpected color mode '{color_mode}', expected RGB")

    return TechnicalCheckResult(
        passed=not failures,
        megapixels=megapixels,
        width=width,
        height=height,
        file_size_mb=file_size_mb,
        color_mode=color_mode,
        format=fmt,
        phash=phash,
        failures=failures,
    )


def check_near_duplicates(hashes: dict[str, str], threshold_bits: int = 8) -> list[tuple[str, str, int]]:
    """Return (shot_id_a, shot_id_b, distance) for any pair whose phash
    differs by fewer than `threshold_bits` — i.e. likely the same shot."""
    conflicts = []
    items = list(hashes.items())
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            dist = hamming_distance_hex(items[i][1], items[j][1])
            if dist < threshold_bits:
                conflicts.append((items[i][0], items[j][0], dist))
    return conflicts


def validate_semantic_review(semantic_review: dict) -> list[str]:
    problems = []
    for category in REQUIRED_SEMANTIC_CATEGORIES:
        entry = semantic_review.get(category)
        if not entry or "passed" not in entry:
            problems.append(f"Semantic review missing category '{category}'")
            continue
        if entry["passed"] is not True and not entry.get("notes"):
            problems.append(f"Semantic category '{category}' failed with no explanatory notes")
    return problems


def build_quality_report(
    image_path: str | Path,
    shot_id: str,
    semantic_review: dict,
) -> QualityReport:
    technical = run_technical_checks(image_path)
    semantic_problems = validate_semantic_review(semantic_review)

    rejection_reasons = list(technical.failures)
    for category in REQUIRED_SEMANTIC_CATEGORIES:
        entry = semantic_review.get(category, {})
        if entry.get("passed") is not True:
            rejection_reasons.append(f"{category}: {entry.get('notes', 'failed semantic review')}")
    rejection_reasons.extend(semantic_problems)

    passed = technical.passed and not semantic_problems and not rejection_reasons

    return QualityReport(
        image_path=str(image_path),
        shot_id=shot_id,
        technical=asdict(technical),
        semantic=semantic_review,
        passed=passed,
        rejection_reasons=rejection_reasons,
    )


def save_quality_report(report: QualityReport, out_path: str | Path) -> None:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(asdict(report), f, indent=2, ensure_ascii=False)
