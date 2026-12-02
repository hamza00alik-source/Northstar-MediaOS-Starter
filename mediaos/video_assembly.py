"""Deterministic FFmpeg timeline assembly for generated video clips.

Each source is normalized before concatenation so different input resolutions,
frame rates and time bases do not make the concat demuxer fail. This module
assembles supplied footage; it does not generate AI video.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Sequence


class VideoAssemblyError(RuntimeError):
    pass


def _escape_filter_path(path: Path) -> str:
    value = path.resolve().as_posix()
    return value.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


def write_subtitles(scenes: Sequence[dict], output_path: str | Path) -> Path:
    """Write SRT captions using the actual generated clip timeline."""
    cursor = 0.0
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
        duration = float(scene["duration_seconds"])
        if duration <= 0:
            raise VideoAssemblyError("Scene durations must be positive.")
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
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
    fit_mode: str = "contain",
    audio_path: str | Path | None = None,
    audio_volume: float = 1.0,
) -> dict:
    """Normalize and concatenate clips into one H.264 MP4.

    contain preserves the complete source frame and pads the canvas; cover
    fills the canvas and center-crops excess edges. Audio is deliberately
    removed in this silent-scene workflow.
    """
    if not clip_paths:
        raise VideoAssemblyError("At least one completed video clip is required.")
    if width < 2 or height < 2 or width % 2 or height % 2:
        raise VideoAssemblyError("Output width and height must be positive even numbers.")
    if fps < 1 or fps > 60:
        raise VideoAssemblyError("Output frame rate must be between 1 and 60.")
    if fit_mode not in {"contain", "cover"}:
        raise VideoAssemblyError("fit_mode must be 'contain' or 'cover'.")
    if not 0.0 <= audio_volume <= 2.0:
        raise VideoAssemblyError("audio_volume must be between 0 and 2.")
    ffmpeg = shutil.which(ffmpeg_bin)
    if not ffmpeg:
        raise VideoAssemblyError("FFmpeg is not installed or not available on PATH.")
    clips = [Path(item).expanduser().resolve() for item in clip_paths]
    missing = [str(item) for item in clips if not item.is_file() or item.stat().st_size == 0]
    if missing:
        raise VideoAssemblyError("Video clip(s) are missing or empty: " + ", ".join(missing))
    audio = Path(audio_path).expanduser().resolve() if audio_path else None
    if audio is not None and (not audio.is_file() or audio.stat().st_size == 0):
        raise VideoAssemblyError("Audio track is missing or empty.")

    output = Path(output_path).expanduser().resolve()
    if output.suffix.lower() != ".mp4":
        raise VideoAssemblyError("Output filename must end in .mp4.")
    output.parent.mkdir(parents=True, exist_ok=True)

    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for clip in clips:
        command += ["-i", str(clip)]
    if audio is not None:
        command += ["-i", str(audio)]

    filters = []
    labels = []
    for index in range(len(clips)):
        label = f"v{index}"
        if fit_mode == "contain":
            fit = (
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black"
            )
        else:
            fit = (
                f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height}"
            )
        filters.append(
            f"[{index}:v]setpts=PTS-STARTPTS,{fit},setsar=1,"
            f"fps={fps},format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append("".join(labels) + f"concat=n={len(clips)}:v=1:a=0[vcat]")

    if subtitle_path:
        subtitles = Path(subtitle_path).expanduser().resolve()
        if not subtitles.is_file():
            raise VideoAssemblyError("Subtitle sidecar does not exist.")
        subtitle_filter = (
            f"subtitles='{_escape_filter_path(subtitles)}':"
            "force_style='FontName=Arial,FontSize=24,PrimaryColour=&H00FFFFFF,"
            "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
            "Alignment=2,MarginV=80'"
        )
        filters.append(f"[vcat]{subtitle_filter}[vout]")
    else:
        filters.append("[vcat]null[vout]")
    if audio is not None:
        audio_index = len(clips)
        filters.append(
            f"[{audio_index}:a]aresample=48000,volume={audio_volume},"
            "apad[aout]"
        )
    command += ["-filter_complex", ";".join(filters), "-map", "[vout]"]
    if audio is not None:
        command += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        command += ["-an"]
    command += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-r", str(fps), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output),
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
        "audio_included": audio is not None,
        "audio_source": str(audio) if audio is not None else None,
        "audio_volume": audio_volume if audio is not None else None,
        "renderer": "ffmpeg_normalized_ai_video_clip_assembly",
        "resolution": f"{width}x{height}",
        "frame_rate": fps,
        "fit_mode": fit_mode,
        "output_bytes": output.stat().st_size,
    }
