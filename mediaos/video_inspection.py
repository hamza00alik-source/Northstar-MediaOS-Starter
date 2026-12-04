"""CPU-only sampled-frame inspection for Northstar videos.

This module reports technical visual signals only. It does not identify people,
characters, objects, brand marks, factual errors, or semantic continuity.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageFilter, ImageStat


class VideoInspectionError(ValueError):
    """Raised when a video cannot be safely inspected."""


def _run(command: list[str], *, timeout: int = 90) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        raise VideoInspectionError(f"Media inspection command failed: {type(exc).__name__}") from None


def _frame_metrics(path: Path) -> dict[str, Any]:
    with Image.open(path) as source:
        image = source.convert("L").resize((64, 64))
    stat = ImageStat.Stat(image)
    pixels = list(image.getdata())
    mean = stat.mean[0]
    contrast = stat.stddev[0]
    histogram = image.histogram()
    total = sum(histogram) or 1
    entropy = -sum((n / total) * math.log2(n / total) for n in histogram if n)
    edges = image.filter(ImageFilter.FIND_EDGES)
    edge_mean = ImageStat.Stat(edges).mean[0]
    # 8x8 average hash; stable, cheap and intentionally only a coarse signal.
    tiny = image.resize((8, 8))
    values = list(tiny.getdata())
    average = sum(values) / len(values)
    ahash = sum((1 << i) for i, value in enumerate(values) if value >= average)
    return {
        "mean_luminance": round(mean, 2),
        "contrast": round(contrast, 2),
        "entropy_bits": round(entropy, 3),
        "edge_density": round(edge_mean / 255.0, 4),
        "average_hash": f"{ahash:016x}",
    }


def _hash_distance(left: str, right: str) -> int:
    return (int(left, 16) ^ int(right, 16)).bit_count()


def inspect_video_visuals(
    video_path: str | Path,
    *,
    sample_count: int = 8,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
) -> dict[str, Any]:
    """Sample frames across a video and return conservative visual QA flags."""
    target = Path(video_path).expanduser().resolve()
    if not target.is_file() or target.stat().st_size == 0:
        raise VideoInspectionError("Video file does not exist or is empty.")
    if not 2 <= sample_count <= 32:
        raise VideoInspectionError("sample_count must be between 2 and 32.")
    if not shutil.which(ffmpeg) or not shutil.which(ffprobe):
        raise VideoInspectionError("FFmpeg and FFprobe must be installed.")

    probe = _run([
        ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(target),
    ])
    try:
        duration = float(json.loads(probe.stdout)["format"]["duration"])
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        raise VideoInspectionError("FFprobe did not return a valid video duration.") from None
    if not math.isfinite(duration) or duration <= 0:
        raise VideoInspectionError("Video duration must be positive and finite.")

    samples: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="northstar-visual-") as temp:
        folder = Path(temp)
        for index in range(sample_count):
            timestamp = min(duration - 0.001, duration * (index + 0.5) / sample_count)
            frame = folder / f"frame-{index:02d}.jpg"
            _run([
                ffmpeg, "-v", "error", "-ss", f"{timestamp:.3f}", "-i", str(target),
                "-frames:v", "1", "-vf", "scale=256:-2", "-q:v", "3", str(frame),
            ])
            if not frame.is_file() or frame.stat().st_size == 0:
                raise VideoInspectionError(f"Could not decode sample frame {index}.")
            metrics = _frame_metrics(frame)
            metrics.update({"index": index, "timestamp_seconds": round(timestamp, 3)})
            samples.append(metrics)

    flags: list[str] = []
    if any(item["mean_luminance"] < 4 for item in samples):
        flags.append("near_black_sample")
    if any(item["contrast"] < 5 for item in samples):
        flags.append("very_low_contrast_sample")
    if any(item["entropy_bits"] < 1.0 for item in samples):
        flags.append("very_low_visual_entropy")
    if any(item["edge_density"] < 0.008 for item in samples):
        flags.append("very_low_edge_density")
    distances = [
        _hash_distance(samples[i - 1]["average_hash"], samples[i]["average_hash"])
        for i in range(1, len(samples))
    ]
    if distances and sum(distance <= 2 for distance in distances) >= max(2, len(distances) // 2):
        flags.append("many_near_duplicate_sampled_frames")

    # Hashes are useful for comparison but need not be returned in user-facing reports.
    public_samples = [
        {key: value for key, value in item.items() if key != "average_hash"}
        for item in samples
    ]
    return {
        "inspection_version": "1.0",
        "video_path": str(target),
        "duration_seconds": round(duration, 3),
        "sample_count": sample_count,
        "quality_status": "review_required" if flags else "no_technical_visual_flags",
        "flags": flags,
        "adjacent_hash_distances": distances,
        "samples": public_samples,
        "interpretation": (
            "Heuristic frame samples only. No flag does not prove visual quality, "
            "character identity, semantic continuity, factual accuracy, or publication rights."
        ),
    }
