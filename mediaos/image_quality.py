"""Technical decoding and conservative visual-signal inspection for image assets."""
from __future__ import annotations

import hashlib
import math
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

MAX_BYTES = 25 * 1024 * 1024
MIN_DIMENSION = 256
MAX_DIMENSION = 8192
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}


class ImageQualityError(ValueError):
    pass


def _visual_signals(image: Image.Image) -> tuple[list[str], str]:
    """Return review flags, never an aesthetic pass/fail verdict."""
    sample = image.convert("RGB").resize((256, 256))
    gray = sample.convert("L")
    stats = ImageStat.Stat(gray)
    mean_luma = stats.mean[0]
    contrast = stats.stddev[0]
    histogram = gray.histogram()
    total = sum(histogram)
    entropy = -sum((count / total) * math.log2(count / total)
                   for count in histogram if count)
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edge_stats = ImageStat.Stat(edges)
    edge_density = sum(1 for value in edges.getdata() if value > 32) / (256 * 256)

    flags: list[str] = []
    if contrast < 8:
        flags.append("low_contrast_or_near_uniform")
    if entropy < 1.5:
        flags.append("very_low_visual_detail")
    if mean_luma < 8:
        flags.append("almost_entirely_dark")
    elif mean_luma > 247:
        flags.append("almost_entirely_bright")
    ratio = max(image.width / image.height, image.height / image.width)
    if ratio > 2.5:
        flags.append("extreme_aspect_ratio")
    if edge_density < 0.002:
        flags.append("very_few_detected_edges")

    status = "flags_found" if flags else "no_obvious_flags"
    return flags, status


def inspect_image_bytes(data: bytes) -> dict:
    if not data:
        raise ImageQualityError("Image file is empty.")
    if len(data) > MAX_BYTES:
        raise ImageQualityError(f"Image exceeds the {MAX_BYTES // (1024 * 1024)} MB limit.")
    try:
        with Image.open(BytesIO(data)) as image:
            image_format = (image.format or "").upper()
            width, height = image.size
            if image_format not in ALLOWED_FORMATS:
                raise ImageQualityError("Only PNG, JPEG and WebP images are accepted.")
            if width < MIN_DIMENSION or height < MIN_DIMENSION:
                raise ImageQualityError(f"Image dimensions must be at least {MIN_DIMENSION}×{MIN_DIMENSION}px.")
            if width > MAX_DIMENSION or height > MAX_DIMENSION:
                raise ImageQualityError(f"Image dimensions cannot exceed {MAX_DIMENSION}px on either side.")
            if getattr(image, "n_frames", 1) != 1:
                raise ImageQualityError("Animated images are not accepted as scene stills.")
            image.verify()
        with Image.open(BytesIO(data)) as decoded:
            decoded.load()
            visual_flags, visual_status = _visual_signals(decoded)
    except ImageQualityError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ImageQualityError("Image could not be decoded safely; file may be corrupt or unsupported.") from exc
    return {
        "format": image_format,
        "width": width,
        "height": height,
        "byte_size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "quality_status": "passed",
        "quality_notes": "Technical checks passed: decoded image, supported format, dimensions and size.",
        "visual_inspection_status": visual_status,
        "visual_flags": visual_flags,
    }


def inspect_image_file(path: str | Path) -> dict:
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        raise ImageQualityError("Image file does not exist.")
    if file_path.stat().st_size > MAX_BYTES:
        raise ImageQualityError(f"Image exceeds the {MAX_BYTES // (1024 * 1024)} MB limit.")
    return inspect_image_bytes(file_path.read_bytes())
