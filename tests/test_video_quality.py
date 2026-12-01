import json
import subprocess
from mediaos.video_quality import inspect_video_file

def test_video_probe_reports_missing_ffprobe(tmp_path, monkeypatch):
    monkeypatch.setattr("mediaos.video_quality.shutil.which", lambda _: None)
    result = inspect_video_file(tmp_path / "missing.mp4")
    assert result["quality_status"] == "unavailable"

def test_video_probe_rejects_invalid_container(tmp_path, monkeypatch):
    path = tmp_path / "bad.mp4"
    path.write_bytes(b"not a video")
    monkeypatch.setattr("mediaos.video_quality.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("mediaos.video_quality.subprocess.run", lambda *a, **k: subprocess.CompletedProcess(a[0], 1, "", "invalid"))
    assert inspect_video_file(path)["quality_status"] == "failed"

def test_video_probe_checks_audio_duration_and_dimensions(tmp_path, monkeypatch):
    path = tmp_path / "valid.mp4"
    path.write_bytes(b"fixture")
    payload = {"format": {"format_name": "mov,mp4", "duration": "24.5"},
               "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1080, "height": 1920, "r_frame_rate": "30/1"},
                           {"codec_type": "audio", "codec_name": "aac"}]}
    monkeypatch.setattr("mediaos.video_quality.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("mediaos.video_quality.subprocess.run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, json.dumps(payload), ""))
    result = inspect_video_file(path, expected_audio=True)
    assert result["quality_status"] == "passed"
    assert result["metadata"]["width"] == 1080
    assert result["metadata"]["has_audio"] is True

def test_video_probe_flags_missing_audio(tmp_path, monkeypatch):
    path = tmp_path / "silent.mp4"
    path.write_bytes(b"fixture")
    payload = {"format": {"duration": "25"}, "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720, "r_frame_rate": "30/1"}]}
    monkeypatch.setattr("mediaos.video_quality.shutil.which", lambda _: "/usr/bin/ffprobe")
    monkeypatch.setattr("mediaos.video_quality.subprocess.run", lambda *a, **k: subprocess.CompletedProcess(a[0], 0, json.dumps(payload), ""))
    result = inspect_video_file(path, expected_audio=True)
    assert result["quality_status"] == "failed"
    assert "Audio stream" in result["quality_notes"]
