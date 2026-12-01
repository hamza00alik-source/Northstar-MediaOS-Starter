"""Local FFmpeg finishing for approved still-image storyboards.

Outputs motion-graphics/slideshow MP4s. This is not genuine AI video generation.
"""
from pathlib import Path
import shutil
import subprocess
from typing import Literal, Sequence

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


def _video_filter(index: int, duration: int, width: int, height: int,
                  motion_mode: str) -> str:
    label = f"v{index}"
    if motion_mode == "ken_burns":
        frames = max(1, round(duration * 25))
        scaled_width, scaled_height = round(width * 1.10), round(height * 1.10)
        return (
            f"[{index}:v]scale={scaled_width}:{scaled_height}:"
            f"force_original_aspect_ratio=increase,crop={scaled_width}:{scaled_height},setsar=1,"
            f"zoompan=z='min(zoom+0.0005,1.08)':d=1:s={width}x{height}:fps=25:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)',"
            f"trim=end_frame={frames},setpts=PTS-STARTPTS,format=yuv420p[{label}]"
        )
    if motion_mode == "static":
        return (
            f"[{index}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps=25,format=yuv420p[{label}]"
        )
    raise RenderError("motion_mode must be 'static' or 'ken_burns'.")


def render_storyboard(
    draft: StoryDraft,
    image_paths: Sequence[str],
    output_path: str,
    voiceover_path: str | None = None,
    ffmpeg_bin: str = "ffmpeg",
    width: int = 1080,
    height: int = 1920,
    motion_mode: Literal["static", "ken_burns"] = "ken_burns",
    audio_fade_seconds: float = 0.25,
) -> dict:
    if len(image_paths) != len(draft.storyboard):
        raise RenderError("Provide exactly one approved image for each storyboard shot.")
    if motion_mode not in {"static", "ken_burns"}:
        raise RenderError("motion_mode must be 'static' or 'ken_burns'.")
    if not 0 <= audio_fade_seconds <= 2:
        raise RenderError("audio_fade_seconds must be between 0 and 2.")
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
    for index, shot in enumerate(draft.storyboard):
        filters.append(_video_filter(index, shot.duration_seconds, width, height, motion_mode))
        labels.append(f"[v{index}]")
    filters.append("".join(labels) + f"concat=n={len(images)}:v=1:a=0[vout]")
    command += ["-filter_complex", ";".join(filters), "-map", "[vout]"]
    if audio:
        audio_index = len(images)
        audio_filters = f"aresample=48000,apad,atrim=duration={total}"
        if audio_fade_seconds:
            fade = min(audio_fade_seconds, total / 2)
            audio_filters += f",afade=t=in:st=0:d={fade},afade=t=out:st={total - fade}:d={fade}"
        command += ["-map", f"{audio_index}:a:0", "-af", audio_filters, "-c:a", "aac"]
    command += ["-t", str(total), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(output)]

    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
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
        "audio_fade_seconds": audio_fade_seconds if audio else 0,
        "motion_mode": motion_mode,
        "renderer": "ffmpeg_still_image_motion_graphics",
        "quality_checks": {
            "subtitle_sidecar_created": subtitle_path.is_file(),
            "output_file_created": output.is_file(),
            "output_nonempty": output.is_file() and output.stat().st_size > 0,
        },
    }
