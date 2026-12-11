import pytest
from PIL import Image

from core.image_processing.processor import process_image


def test_process_image_converts_to_jpeg_srgb(tmp_path):
    src = tmp_path / "src.png"
    Image.new("RGB", (2500, 2000)).save(src)
    out_dir = tmp_path / "out"
    result = process_image(src, out_dir)
    assert result.format == "JPEG"
    assert result.color_profile == "sRGB"
    assert result.processed_path.endswith(".jpg")
    assert (out_dir / "src.jpg").exists()


def test_process_image_never_touches_source(tmp_path):
    src = tmp_path / "src.png"
    Image.new("RGB", (2500, 2000)).save(src)
    original_bytes = src.read_bytes()
    process_image(src, tmp_path / "out")
    assert src.read_bytes() == original_bytes


def test_process_image_downsamples_oversized_image(tmp_path):
    src = tmp_path / "huge.png"
    Image.new("RGB", (15000, 10000)).save(src)  # 150MP > 100MP max
    result = process_image(src, tmp_path / "out")
    assert result.megapixels <= 100.0


def test_process_image_rejects_below_minimum_resolution(tmp_path):
    src = tmp_path / "tiny.png"
    Image.new("RGB", (500, 500)).save(src)  # 0.25MP < 4MP min
    with pytest.raises(ValueError, match="minimum resolution"):
        process_image(src, tmp_path / "out")
