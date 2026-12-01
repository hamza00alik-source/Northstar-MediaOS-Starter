"""Local FFmpeg renderer for approved still-image storyboards.

This creates a motion-graphics/slideshow MP4 from supplied original images.
It does not generate images or AI video.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import Sequence

from mediaos.models import StoryDraft


class RenderError(RuntimeError):
    pass


def build_srt(draft: StoryDraft) -> str:
    def stamp(seconds: float) -> str:
        whole = int(seconds)
        millis = round((seconds - whole) * 1000)
        if millis == 1000:
            whole += 1
            millis = 0
        hours, remainder = divmod(whole, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"

    blocks = []
    for index, shot in enumerate(draft.storyboard, start=1):
        start = shot.start_seconds
        end = shot.start_seconds + shot.duration_seconds
        blocks.append(f"{index}\n{stamp(start)} --> {stamp(end)}\n{shot.voiceover}")
    return "\n\n".join(blocks) + "\n"


def render_storyboard(
    draft: StoryDraft,
    image_paths: Sequence[str],
    output_path: str,
    voiceover_path: str | None = None,
    ffmpeg_bin: str = "ffmpeg",
    width: int = 1080,
    height: int = 1920,
) -> dict:
    if len(image_paths) != len(draft.storyboard):
        raise RenderError("Provide exactly one approved image for each storyboard shot.")
    ffmpeg = shutil.which(ffmpeg_bin)
    if not ffmpeg:
        raise RenderError("FFmpeg is not installed or not available on PATH.")

    images = [Path(item).expanduser().resolve() for item in image_paths]
    missing = [str(path) for path in images if not path.is_file()]
    if missing:
        raise RenderError("Scene image file(s) not found: " + ", ".join(missing))
    audio = Path(voiceover_path).expanduser().resolve() if voiceover_path else None
    if audio is not None and not audio.is_file():
        raise RenderError(f"Voiceover audio file not found: {audio}")

    output = Path(output_path).expanduser().resolve()
    if output.suffix.lower() != ".mp4":
        raise RenderError("Output filename must end in .mp4.")
    output.parent.mkdir(parents=True, exist_ok=True)
    total = draft.target_duration_seconds

    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for image_path, shot in zip(images, draft.storyboard):
        command += ["-loop", "1", "-framerate", "25", "-t",
                    str(shot.duration_seconds), "-i", str(image_path)]
    if audio:
        command += ["-i", str(audio)]

    filters = []
    labels = []
    for index in range(len(images)):
        label = f"v{index}"
        filters.append(
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps=25,format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append("".join(labels) + f"concat=n={len(images)}:v=1:a=0[vout]")
    command += ["-filter_complex", ";".join(filters), "-map", "[vout]"]
    if audio:
        audio_index = len(images)
        command += ["-map", f"{audio_index}:a:0", "-af",
                    f"aresample=48000,apad,atrim=duration={total}", "-c:a", "aac"]
    command += ["-t", str(total), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(output)]

    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "FFmpeg failed").strip()[-1500:]
        raise RenderError(detail) from exc

    subtitle_path = output.with_suffix(".srt")
    subtitle_path.write_text(build_srt(draft), encoding="utf-8")
    return {
        "output_path": str(output),
        "subtitle_path": str(subtitle_path),
        "duration_seconds": total,
        "resolution": f"{width}x{height}",
        "audio_included": audio is not None,
        "renderer": "ffmpeg_still_image_motion_graphics",
    }
