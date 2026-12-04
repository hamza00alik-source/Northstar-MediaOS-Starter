"""Local CogVideoX-2B text-to-video worker.

This adapter runs the open checkpoint through Diffusers on the user's own
machine. It never calls an inference API. Model downloads are opt-in and can
be disabled for fully offline runs.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


MODEL_ID = "zai-org/CogVideoX-2b"
MODEL_LICENSE = "Apache-2.0"
MAX_PROMPT_TOKENS = 226
DEFAULT_FRAMES = 49
DEFAULT_FPS = 8


class CogVideoXError(RuntimeError):
    """Base error for the local CogVideoX worker."""


class CogVideoXBlocked(CogVideoXError):
    """Raised when a requested execution mode is not explicitly permitted."""


@dataclass(frozen=True)
class CogVideoXConfig:
    output_dir: str = "outputs/neural"
    model_id: str = MODEL_ID
    revision: str = "main"
    device: str = "auto"
    local_files_only: bool = True
    allow_download: bool = False
    allow_slow_cpu: bool = False
    seed: int = 42
    steps: int = 50
    guidance_scale: float = 6.0
    num_frames: int = DEFAULT_FRAMES
    fps: int = DEFAULT_FPS

    def validate(self) -> None:
        if self.model_id != MODEL_ID:
            raise CogVideoXBlocked(f"Only the reviewed checkpoint {MODEL_ID} is enabled.")
        if not self.revision.strip():
            raise ValueError("A model revision is required.")
        if self.device not in {"auto", "cuda", "cpu"}:
            raise ValueError("device must be auto, cuda or cpu.")
        if self.steps < 1 or self.steps > 100:
            raise ValueError("steps must be between 1 and 100.")
        if self.num_frames != DEFAULT_FRAMES:
            raise ValueError("The reviewed CogVideoX-2B profile is fixed at 49 frames.")
        if self.fps != DEFAULT_FPS:
            raise ValueError("The reviewed CogVideoX-2B profile is fixed at 8 fps.")
        if not 0 <= self.seed <= 2**32 - 1:
            raise ValueError("seed must fit an unsigned 32-bit integer.")
        if self.guidance_scale <= 0:
            raise ValueError("guidance_scale must be positive.")
        if not self.local_files_only and not self.allow_download:
            raise CogVideoXBlocked("Model downloads are disabled. Set allow_download=True explicitly.")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_device(torch: Any, requested: str, allow_slow_cpu: bool) -> str:
    if requested == "cuda":
        if not torch.cuda.is_available():
            raise CogVideoXBlocked("CUDA was requested but no CUDA GPU is available.")
        return "cuda"
    if requested == "cpu":
        device = "cpu"
    else:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cpu" and not allow_slow_cpu:
        raise CogVideoXBlocked(
            "CogVideoX-2B CPU inference is experimental and extremely slow. "
            "Pass allow_slow_cpu=True only on a high-memory computer; this phone profile is not supported."
        )
    return device


def generate_video(
    prompt: str,
    *,
    config: CogVideoXConfig | None = None,
    pipeline: Any | None = None,
    torch_module: Any | None = None,
) -> dict[str, Any]:
    """Generate a real neural MP4 locally and return a verifiable receipt.

    Dependency injection is provided for tests. Production calls lazily import
    PyTorch and Diffusers, and use local_files_only unless download is explicitly
    enabled in the config.
    """
    cfg = config or CogVideoXConfig()
    cfg.validate()
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("A non-empty prompt is required.")

    if torch_module is None:
        try:
            import torch as torch_module
        except ImportError as exc:
            raise CogVideoXError(
                "PyTorch is missing. Install Northstar with the video-cogvideox extra."
            ) from exc

    device = _resolve_device(torch_module, cfg.device, cfg.allow_slow_cpu)
    if pipeline is None:
        try:
            from diffusers import CogVideoXPipeline
            from diffusers.utils import export_to_video
        except ImportError as exc:
            raise CogVideoXError(
                "Diffusers is missing. Install Northstar with the video-cogvideox extra."
            ) from exc
        dtype = torch_module.float16 if device == "cuda" else torch_module.float32
        try:
            pipeline = CogVideoXPipeline.from_pretrained(
                cfg.model_id,
                revision=cfg.revision,
                torch_dtype=dtype,
                local_files_only=cfg.local_files_only,
            )
        except Exception as exc:
            if cfg.local_files_only:
                raise CogVideoXError(
                    "The checkpoint is not present in the local Hugging Face cache. "
                    "Re-run once with allow_download=True on a connected computer."
                ) from exc
            raise CogVideoXError(f"Could not load the local CogVideoX checkpoint: {type(exc).__name__}") from exc
    else:
        try:
            from diffusers.utils import export_to_video
        except ImportError:
            export_to_video = None

    tokenizer = getattr(pipeline, "tokenizer", None)
    if tokenizer is not None:
        tokenized = tokenizer(prompt, add_special_tokens=True, truncation=False)
        token_ids = tokenized.get("input_ids", [])
        if token_ids and isinstance(token_ids[0], list):
            token_ids = token_ids[0]
        if len(token_ids) > MAX_PROMPT_TOKENS:
            raise ValueError(f"Prompt exceeds the model's {MAX_PROMPT_TOKENS}-token limit.")

    if device == "cuda":
        # Diffusers' sequential offload lowers VRAM demand but is slower.
        if hasattr(pipeline, "enable_sequential_cpu_offload"):
            pipeline.enable_sequential_cpu_offload()
        elif hasattr(pipeline, "to"):
            pipeline.to(device)
    elif hasattr(pipeline, "to"):
        pipeline.to("cpu")

    vae = getattr(pipeline, "vae", None)
    if vae is not None:
        if hasattr(vae, "enable_slicing"):
            vae.enable_slicing()
        if hasattr(vae, "enable_tiling"):
            vae.enable_tiling()

    generator = torch_module.Generator(device=device).manual_seed(cfg.seed)
    try:
        result = pipeline(
            prompt=prompt,
            num_videos_per_prompt=1,
            num_inference_steps=cfg.steps,
            num_frames=cfg.num_frames,
            guidance_scale=cfg.guidance_scale,
            generator=generator,
        )
        frames = result.frames[0]
    except Exception as exc:
        raise CogVideoXError(f"CogVideoX inference failed: {type(exc).__name__}: {exc}") from exc

    output_dir = Path(cfg.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"cogvideox-{cfg.seed}.mp4"
    if output_path.exists():
        raise CogVideoXBlocked(f"Refusing to overwrite existing output: {output_path}")

    if export_to_video is None:
        try:
            from diffusers.utils import export_to_video
        except ImportError as exc:
            raise CogVideoXError("Diffusers video export utility is unavailable.") from exc
    export_to_video(frames, str(output_path), fps=cfg.fps)

    if not output_path.is_file() or output_path.stat().st_size < 1024:
        raise CogVideoXError("The model did not produce a valid-sized MP4 file.")
    with output_path.open("rb") as stream:
        header = stream.read(16)
    if b"ftyp" not in header:
        output_path.unlink(missing_ok=True)
        raise CogVideoXError("The generated output is not an MP4 container.")

    receipt = {
        "provider_id": "northstar-local-cogvideox",
        "model_id": cfg.model_id,
        "model_revision": cfg.revision,
        "model_license": MODEL_LICENSE,
        "device": device,
        "prompt": prompt,
        "seed": cfg.seed,
        "steps": cfg.steps,
        "frames": cfg.num_frames,
        "fps": cfg.fps,
        "duration_seconds": cfg.num_frames / cfg.fps,
        "path": str(output_path),
        "size_bytes": output_path.stat().st_size,
        "sha256": _sha256(output_path),
        "generation_mode": "local_neural_text_to_video",
        "hosted_inference": False,
    }
    receipt_path = output_path.with_suffix(".receipt.json")
    receipt_path.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    receipt["receipt_path"] = str(receipt_path)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a local CogVideoX-2B neural video.")
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--output-dir", default="outputs/neural")
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--steps", type=int, default=50)
    parser.add_argument("--download", action="store_true", help="Allow downloading open weights from Hugging Face.")
    parser.add_argument("--allow-slow-cpu", action="store_true", help="Explicitly allow experimental, very slow CPU inference.")
    args = parser.parse_args()
    cfg = CogVideoXConfig(
        output_dir=args.output_dir,
        device=args.device,
        seed=args.seed,
        steps=args.steps,
        local_files_only=not args.download,
        allow_download=args.download,
        allow_slow_cpu=args.allow_slow_cpu,
    )
    receipt = generate_video(args.prompt, config=cfg)
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
