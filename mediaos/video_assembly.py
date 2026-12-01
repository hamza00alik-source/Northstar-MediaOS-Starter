"""Assemble downloaded AI video clips and burn in script subtitles."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence


class VideoAssemblyError(RuntimeError):
    pass


def _escape_filter_path(path: Path) -> str:
    value = path.resolve().as_posix()
    return value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def write_subtitles(scenes: Sequence[dict], output_path: str | Path) -> Path:
    """Write SRT captions using the actual generated clip timeline."""
    cursor = 0
    blocks = []

    def stamp(seconds: float) -> str:
        whole = int(seconds)
        millis = round((seconds - whole) * 1000)
        if millis == 1000:
            whole += 1
            millis = 0
        hours, remainder = divmod(whole, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"

    for index, scene in enumerate(scenes, start=1):
        duration = int(scene["duration_seconds"])
        text = str(scene.get("voiceover", "")).strip()
        if text:
            blocks.append(
                f"{index}\n{stamp(cursor)} --> {stamp(cursor + duration)}\n{text}"
            )
        cursor += duration
    path = Path(output_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")
    return path


def assemble_video_clips(
    clip_paths: Sequence[str | Path],
    output_path: str | Path,
    subtitle_path: str | Path | None = None,
    ffmpeg_bin: str = "ffmpeg",
) -> dict:
    """Concatenate clips, normalize video format and optionally burn SRT captions."""
    if not clip_paths:
        raise VideoAssemblyError("At least one completed video clip is required.")
    ffmpeg = shutil.which(ffmpeg_bin)
    if not ffmpeg:
        raise VideoAssemblyError("FFmpeg is not installed or not available on PATH.")
    clips = [Path(item).expanduser().resolve() for item in clip_paths]
    missing = [str(item) for item in clips if not item.is_file() or item.stat().st_size == 0]
    if missing:
        raise VideoAssemblyError("Video clip(s) are missing or empty: " + ", ".join(missing))

    output = Path(output_path).expanduser().resolve()
    if output.suffix.lower() != ".mp4":
        raise VideoAssemblyError("Output filename must end in .mp4.")
    output.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="mediaos-concat-") as temp_dir:
        manifest = Path(temp_dir) / "clips.txt"
        manifest.write_text(
            "".join("file '" + str(path).replace("'", "'\\''") + "'\n" for path in clips),
            encoding="utf-8",
        )
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-safe", "0", "-i", str(manifest),
        ]
        if subtitle_path:
            subtitles = Path(subtitle_path).expanduser().resolve()
            if not subtitles.is_file():
                raise VideoAssemblyError("Subtitle sidecar does not exist.")
            command += ["-vf", f"subtitles='{_escape_filter_path(subtitles)}':force_style='FontName=Arial,FontSize=24,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=80'"]
        command += [
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output),
        ]
        try:
            subprocess.run(command, check=True, capture_output=True, text=True)
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or "FFmpeg failed").strip()[-1500:]
            raise VideoAssemblyError(detail) from exc

    if not output.is_file() or output.stat().st_size == 0:
        raise VideoAssemblyError("FFmpeg did not produce a non-empty MP4.")
    return {
        "output_path": str(output),
        "clip_count": len(clips),
        "subtitle_burned_in": bool(subtitle_path),
        "audio_included": False,
        "renderer": "ffmpeg_ai_video_clip_concatenation",
        "output_bytes": output.stat().st_size,
    }
