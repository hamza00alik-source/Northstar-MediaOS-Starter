from pathlib import Path

import pytest

from mediaos.video_assembly import VideoAssemblyError, assemble_video_clips, write_subtitles


def test_srt_uses_actual_clip_timeline(tmp_path):
    path = write_subtitles([
        {"duration_seconds": 8, "voiceover": "Opening scene"},
        {"duration_seconds": 10, "voiceover": "Second scene"},
    ], tmp_path / "captions.srt")
    content = path.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:08,000" in content
    assert "00:00:08,000 --> 00:00:18,000" in content
    assert "Second scene" in content


def test_srt_skips_empty_caption_without_losing_timeline(tmp_path):
    path = write_subtitles([
        {"duration_seconds": 5, "voiceover": ""},
        {"duration_seconds": 8, "voiceover": "Visible caption"},
    ], tmp_path / "captions.srt")
    content = path.read_text(encoding="utf-8")
    assert "00:00:05,000 --> 00:00:13,000" in content
    assert "Visible caption" in content


def test_assembly_rejects_empty_clip_list():
    with pytest.raises(VideoAssemblyError, match="At least one"):
        assemble_video_clips([], "out.mp4")


def test_assembly_rejects_missing_clips(tmp_path, monkeypatch):
    monkeypatch.setattr("mediaos.video_assembly.shutil.which", lambda _: "/usr/bin/ffmpeg")
    with pytest.raises(VideoAssemblyError, match="missing or empty"):
        assemble_video_clips([tmp_path / "missing.mp4"], tmp_path / "out.mp4")


def test_assembly_creates_mp4_and_burns_subtitles(tmp_path, monkeypatch):
    import mediaos.video_assembly as assembly

    monkeypatch.setattr(assembly.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"mock-mp4")
    subtitle = tmp_path / "captions.srt"
    subtitle.write_text("1\n00:00:00,000 --> 00:00:05,000\nCaption\n", encoding="utf-8")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        Path(command[-1]).write_bytes(b"rendered-mp4")
        return None

    monkeypatch.setattr(assembly.subprocess, "run", fake_run)
    result = assemble_video_clips([clip], tmp_path / "final.mp4", subtitle)
    assert result["clip_count"] == 1
    assert result["subtitle_burned_in"] is True
    assert result["audio_included"] is False
    assert "subtitles=" in " ".join(captured["command"])
