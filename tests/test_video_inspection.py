from pathlib import Path

import pytest
from PIL import Image

from mediaos.video_inspection import (
    VideoInspectionError,
    _frame_metrics,
    _hash_distance,
    inspect_video_visuals,
)


def test_frame_metrics_are_stable_and_bounded(tmp_path: Path):
    image = Image.new("L", (64, 64))
    for y in range(64):
        for x in range(64):
            image.putpixel((x, y), (x * 4 + y * 2) % 256)
    target = tmp_path / "gradient.png"
    image.save(target)

    result = _frame_metrics(target)
    assert 0 <= result["mean_luminance"] <= 255
    assert result["contrast"] > 0
    assert 0 <= result["entropy_bits"] <= 8
    assert 0 <= result["edge_density"] <= 1
    assert len(result["average_hash"]) == 16


def test_average_hash_distance_detects_identical_frames():
    assert _hash_distance("0123456789abcdef", "0123456789abcdef") == 0
    assert _hash_distance("0000000000000000", "0000000000000001") == 1


@pytest.mark.parametrize("count", [0, 1, 33])
def test_sample_count_is_bounded_before_media_tools_are_called(tmp_path: Path, count: int):
    target = tmp_path / "video.mp4"
    target.write_bytes(b"not a real video")
    with pytest.raises(VideoInspectionError, match="sample_count"):
        inspect_video_visuals(target, sample_count=count)
