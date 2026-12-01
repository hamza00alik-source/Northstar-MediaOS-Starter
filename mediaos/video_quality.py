"""Technical MP4 validation using FFprobe; never substitutes for human review."""
from __future__ import annotations
import json, os, shutil, subprocess
from pathlib import Path

def inspect_video_file(path: str | Path, *, expected_audio: bool | None = None,
                       min_duration: float = 1.0, max_duration: float = 180.0,
                       ffprobe: str | None = None) -> dict:
    target = Path(path)
    binary = ffprobe or os.getenv("MEDIAOS_FFPROBE_BINARY", "ffprobe")
    executable = shutil.which(binary)
    if not executable:
        return {"quality_status": "unavailable", "quality_notes": "FFprobe is not installed; technical video validation was not run.", "metadata": {}}
    if not target.is_file() or target.stat().st_size == 0:
        return {"quality_status": "failed", "quality_notes": "Video file is missing or empty.", "metadata": {}}
    command = [executable, "-v", "error", "-show_entries",
               "format=duration,format_name:stream=index,codec_type,codec_name,width,height,r_frame_rate",
               "-of", "json", str(target)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"quality_status": "unavailable", "quality_notes": f"FFprobe could not run ({type(exc).__name__}).", "metadata": {}}
    if result.returncode != 0:
        return {"quality_status": "failed", "quality_notes": "FFprobe could not decode/probe the video container.", "metadata": {}}
    try:
        payload = json.loads(result.stdout)
        streams = payload.get("streams", [])
        fmt = payload.get("format", {})
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
        duration = float(fmt.get("duration", 0))
    except (ValueError, TypeError, json.JSONDecodeError, AttributeError):
        return {"quality_status": "failed", "quality_notes": "FFprobe returned malformed media metadata.", "metadata": {}}
    metadata = {
        "container": fmt.get("format_name"), "duration_seconds": duration,
        "video_codec": video.get("codec_name") if video else None,
        "width": video.get("width") if video else None,
        "height": video.get("height") if video else None,
        "frame_rate": video.get("r_frame_rate") if video else None,
        "audio_codec": audio.get("codec_name") if audio else None,
        "has_audio": audio is not None, "file_size_bytes": target.stat().st_size,
    }
    problems = []
    if not video: problems.append("No video stream was found.")
    if duration < min_duration or duration > max_duration:
        problems.append(f"Duration {duration:.2f}s is outside the allowed {min_duration:.0f}-{max_duration:.0f}s range.")
    if video and (not isinstance(video.get("width"), int) or not isinstance(video.get("height"), int) or video["width"] < 2 or video["height"] < 2):
        problems.append("Video dimensions are missing or invalid.")
    if expected_audio is not None and (audio is not None) != expected_audio:
        problems.append("Audio stream presence does not match the expected workflow.")
    return {"quality_status": "failed" if problems else "passed",
            "quality_notes": " ".join(problems) if problems else "FFprobe confirmed a video stream, valid dimensions and duration" + (" with audio." if audio else " without audio."),
            "metadata": metadata}
