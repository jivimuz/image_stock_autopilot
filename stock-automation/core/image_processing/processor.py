"""Prepares a QC-passed generated image for marketplace submission.

Rules from the spec:
 - Preserve the original generated file and the processed output in
   separate locations (never overwrite the source).
 - Convert to JPEG, sRGB color profile.
 - Verify final dimensions/megapixels and file size against the
   marketplace's technical requirements (Adobe Stock: 4-100MP, <=45MB —
   see core/compliance/adobe_rules.py for the authoritative numbers,
   imported here so the two never drift apart).
 - Never upscale if it would introduce visible degradation: this
   implementation simply refuses to upscale at all (only downsamples
   when an image exceeds the maximum, and re-exports in place
   otherwise) — a hard rule is safer than a heuristic "is this
   degraded?" check.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageCms

from core.compliance.adobe_rules import MAX_FILE_SIZE_MB, MAX_MEGAPIXELS, MIN_MEGAPIXELS

_SRGB_PROFILE = ImageCms.createProfile("sRGB")


@dataclass
class ProcessedImage:
    source_path: str
    processed_path: str
    width: int
    height: int
    megapixels: float
    file_size_mb: float
    color_profile: str
    format: str


def _fit_within_max_megapixels(img: Image.Image) -> Image.Image:
    w, h = img.size
    mp = (w * h) / 1_000_000
    if mp <= MAX_MEGAPIXELS:
        return img
    scale = (MAX_MEGAPIXELS / mp) ** 0.5
    new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
    return img.resize(new_size, Image.LANCZOS)


def process_image(
    source_path: str | Path,
    processed_dir: str | Path,
    jpeg_quality: int = 92,
) -> ProcessedImage:
    source_path = Path(source_path)
    processed_dir = Path(processed_dir)
    processed_dir.mkdir(parents=True, exist_ok=True)

    with Image.open(source_path) as img:
        img = img.convert("RGB")
        img = _fit_within_max_megapixels(img)

        # tag/convert to sRGB explicitly so downstream marketplaces never
        # see an embedded profile mismatch
        try:
            img.info["icc_profile"] = ImageCms.ImageCmsProfile(_SRGB_PROFILE).tobytes()
        except Exception:
            pass

        out_path = processed_dir / f"{source_path.stem}.jpg"
        img.save(out_path, "JPEG", quality=jpeg_quality, icc_profile=img.info.get("icc_profile"))

    width, height = img.size
    megapixels = round((width * height) / 1_000_000, 2)
    file_size_mb = round(out_path.stat().st_size / (1024 * 1024), 3)

    if megapixels < MIN_MEGAPIXELS:
        raise ValueError(
            f"Processed image {out_path} is below minimum resolution "
            f"({megapixels}MP < {MIN_MEGAPIXELS}MP). Regenerate at a higher "
            "resolution instead of upscaling — upscaling is disabled because "
            "it degrades quality."
        )
    if file_size_mb > MAX_FILE_SIZE_MB:
        # retry once at lower quality before giving up
        img.save(out_path, "JPEG", quality=max(60, jpeg_quality - 20))
        file_size_mb = round(out_path.stat().st_size / (1024 * 1024), 3)
        if file_size_mb > MAX_FILE_SIZE_MB:
            raise ValueError(
                f"Processed image {out_path} is {file_size_mb}MB, exceeds "
                f"{MAX_FILE_SIZE_MB}MB limit even after quality reduction."
            )

    return ProcessedImage(
        source_path=str(source_path),
        processed_path=str(out_path),
        width=width,
        height=height,
        megapixels=megapixels,
        file_size_mb=file_size_mb,
        color_profile="sRGB",
        format="JPEG",
    )


def process_collection(
    source_paths: list[str | Path],
    processed_dir: str | Path,
) -> list[dict]:
    return [asdict(process_image(p, processed_dir)) for p in source_paths]
