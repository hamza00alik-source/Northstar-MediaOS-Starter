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


def test_assembly_normalizes_mixed_clips_to_vertical_timeline(tmp_path, monkeypatch):
    import mediaos.video_assembly as assembly

    monkeypatch.setattr(assembly.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    clips = [tmp_path / "landscape.mp4", tmp_path / "portrait.mp4"]
    for clip in clips:
        clip.write_bytes(b"mock-mp4")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        Path(command[-1]).write_bytes(b"rendered-mp4")

    monkeypatch.setattr(assembly.subprocess, "run", fake_run)
    result = assemble_video_clips(
        clips, tmp_path / "vertical.mp4", width=1080, height=1920, fps=30,
        fit_mode="contain",
    )
    graph = captured["command"][captured["command"].index("-filter_complex") + 1]
    assert graph.count("scale=1080:1920") == 2
    assert graph.count("fps=30") == 2
    assert "pad=1080:1920" in graph
    assert "concat=n=2" in graph
    assert result["resolution"] == "1080x1920"
    assert result["frame_rate"] == 30
    assert result["renderer"] == "ffmpeg_normalized_ai_video_clip_assembly"


def test_assembly_rejects_odd_output_dimensions(tmp_path, monkeypatch):
    import mediaos.video_assembly as assembly

    monkeypatch.setattr(assembly.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"mock-mp4")
    with pytest.raises(VideoAssemblyError, match="even numbers"):
        assemble_video_clips([clip], tmp_path / "out.mp4", width=1081, height=1920)


def test_assembly_rejects_invalid_fit_mode(tmp_path, monkeypatch):
    import mediaos.video_assembly as assembly

    monkeypatch.setattr(assembly.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"mock-mp4")
    with pytest.raises(VideoAssemblyError, match="fit_mode"):
        assemble_video_clips([clip], tmp_path / "out.mp4", fit_mode="stretch")


def test_assembly_includes_audio_track_and_pads_to_video_end(tmp_path, monkeypatch):
    import mediaos.video_assembly as assembly

    monkeypatch.setattr(assembly.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    clip = tmp_path / "clip.mp4"
    audio = tmp_path / "approved-audio.wav"
    clip.write_bytes(b"mock-mp4")
    audio.write_bytes(b"mock-wav")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        Path(command[-1]).write_bytes(b"rendered-with-audio")

    monkeypatch.setattr(assembly.subprocess, "run", fake_run)
    result = assemble_video_clips(
        [clip], tmp_path / "final.mp4", audio_path=audio, audio_volume=0.7,
    )
    graph = captured["command"][captured["command"].index("-filter_complex") + 1]
    assert "[1:a]aresample=48000,volume=0.7,apad[aout]" in graph
    assert "-map" in captured["command"]
    assert "[aout]" in captured["command"]
    assert "-shortest" in captured["command"]
    assert result["audio_included"] is True
    assert result["audio_volume"] == 0.7


def test_assembly_rejects_missing_audio_track(tmp_path, monkeypatch):
    import mediaos.video_assembly as assembly

    monkeypatch.setattr(assembly.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"mock-mp4")
    with pytest.raises(VideoAssemblyError, match="Audio track is missing"):
        assemble_video_clips([clip], tmp_path / "out.mp4", audio_path=tmp_path / "missing.wav")


def test_assembly_rejects_out_of_range_audio_volume(tmp_path):
    with pytest.raises(VideoAssemblyError, match="audio_volume"):
        assemble_video_clips([], tmp_path / "out.mp4", audio_volume=3.0)


def test_real_ffmpeg_mixed_clip_assembly_with_audio(tmp_path):
    import shutil
    import subprocess

    from mediaos.video_quality import inspect_video_file

    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg and FFprobe are required for the real-media integration test.")

    landscape = tmp_path / "landscape.mp4"
    portrait = tmp_path / "portrait.mp4"
    audio = tmp_path / "narration.wav"
    output = tmp_path / "final-vertical.mp4"

    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=navy:s=640x360:r=24:d=1",
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(landscape),
    ], check=True, capture_output=True)
    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "color=c=orange:s=360x640:r=30:d=1",
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(portrait),
    ], check=True, capture_output=True)
    subprocess.run([
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.8",
        "-c:a", "pcm_s16le", str(audio),
    ], check=True, capture_output=True)

    result = assemble_video_clips(
        [landscape, portrait], output, audio_path=audio,
        width=540, height=960, fps=24, fit_mode="contain",
    )
    report = inspect_video_file(output, expected_audio=True, min_duration=1.5, max_duration=3.0)
    assert result["audio_included"] is True
    assert result["resolution"] == "540x960"
    assert report["quality_status"] == "passed", report["quality_notes"]
    assert report["metadata"]["width"] == 540
    assert report["metadata"]["height"] == 960
    assert report["metadata"]["has_audio"] is True
