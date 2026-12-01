from io import BytesIO

import pytest
from PIL import Image

from mediaos.image_quality import ImageQualityError, inspect_image_bytes


def make_png(size=(512, 512)):
    image = Image.new("RGB", size, (20, 80, 120))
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


def test_rejects_corrupt_and_too_small_images():
    with pytest.raises(ImageQualityError, match="decoded safely"):
        inspect_image_bytes(b"not an image")
    with pytest.raises(ImageQualityError, match="at least"):
        inspect_image_bytes(make_png((128, 128)))
