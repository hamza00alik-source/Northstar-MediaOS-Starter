from io import BytesIO

import pytest
from PIL import Image, ImageDraw

from mediaos.image_quality import ImageQualityError, inspect_image_bytes


def make_png(size=(512, 512), flat=False):
    image = Image.new("RGB", size, (12, 12, 12) if flat else (20, 80, 120))
    if not flat:
        draw = ImageDraw.Draw(image)
        for x in range(0, size[0], 32):
            draw.line((x, 0, x, size[1]), fill=(220, 180, 80), width=5)
        for y in range(0, size[1], 32):
            draw.line((0, y, size[0], y), fill=(40, 180, 220), width=5)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_valid_image_reports_dimensions_size_and_checksum():
    data = make_png()
    report = inspect_image_bytes(data)
    assert report["quality_status"] == "passed"
    assert report["format"] == "PNG"
    assert report["width"] == 512
    assert report["height"] == 512
    assert report["byte_size"] == len(data)
    assert len(report["sha256"]) == 64
    assert report["visual_inspection_status"] in {"flags_found", "no_obvious_flags"}


def test_visual_inspection_flags_near_uniform_dark_image_without_rejecting_it():
    report = inspect_image_bytes(make_png(flat=True))
    assert report["quality_status"] == "passed"
    assert "almost_entirely_dark" in report["visual_flags"]
    assert "low_contrast_or_near_uniform" in report["visual_flags"]


def test_rejects_corrupt_and_too_small_images():
    with pytest.raises(ImageQualityError, match="decoded safely"):
        inspect_image_bytes(b"not an image")
    with pytest.raises(ImageQualityError, match="at least"):
        inspect_image_bytes(make_png((128, 128)))
