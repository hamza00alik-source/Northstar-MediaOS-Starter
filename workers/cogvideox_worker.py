#!/usr/bin/env python3
"""Northstar isolated CogVideoX text-to-video worker.

JSON Lines protocol on stdin/stdout. Diagnostics go to stderr.
This worker is inert unless the local-inference and license-review gates are set.
It never performs hosted inference or grants publication/training rights.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = 1
MODEL_ID = "cogvideox-2b"
DEFAULT_REPOSITORY = "zai-org/CogVideoX-2b"
MAX_LINE_BYTES = 64 * 1024
MAX_PROMPT_CHARS = 12_000
OUTPUT_ROOT = Path(os.environ.get("NORTHSTAR_OUTPUT_DIR", "./northstar-generated")).resolve()


def emit(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n")
    sys.stdout.flush()


def fail(request_id: str, code: str, message: str, retryable: bool = False) -> None:
    emit({
        "message_type": "failed",
        "protocol_version": PROTOCOL_VERSION,
        "request_id": request_id,
        "error_code": code,
        "message": message[:1000],
        "retryable": retryable,
    })


def validate_request(message: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    if message.get("message_type") != "generate":
        raise ValueError("unsupported_message_type")
    if message.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError("unsupported_protocol")
    request = message.get("request")
    policy = message.get("policy")
    if not isinstance(request, dict) or not isinstance(policy, dict):
        raise ValueError("missing_request_or_policy")
    if request.get("schema_version") != 1:
        raise ValueError("unsupported_request_schema")
    request_id = request.get("request_id")
    if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", request_id):
        raise ValueError("invalid_request_id")
    if request.get("model_id") != MODEL_ID:
        raise ValueError("unsupported_model")
    if not isinstance(request.get("model_revision"), str) or not re.fullmatch(r"[0-9a-fA-F]{40}", request["model_revision"]):
        raise ValueError("model_revision_must_be_immutable_40_character_commit")
    if request.get("modality") != "text_to_video":
        raise ValueError("unsupported_modality")
    prompt = request.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError("invalid_prompt")
    negative = request.get("negative_prompt")
    if negative is not None and (not isinstance(negative, str) or len(negative) > MAX_PROMPT_CHARS):
        raise ValueError("invalid_negative_prompt")
    duration = request.get("duration_seconds")
    width, height, fps = request.get("width"), request.get("height"), request.get("fps")
    if duration != 6:
        raise ValueError("cogvideox_2b_worker_requires_6_second_output")
    if (width, height, fps) != (720, 480, 8):
        raise ValueError("cogvideox_2b_worker_requires_720x480_at_8fps")
    if policy.get("runtime") != "local":
        raise ValueError("hosted_runtime_not_supported")
    if policy.get("model_enabled") is not True:
        raise ValueError("model_disabled_by_policy")
    if policy.get("generation_allowed") is not True:
        raise ValueError("generation_not_allowed_by_policy")
    if policy.get("license_reviewed") is not True:
        raise ValueError("model_license_not_reviewed")
    if os.environ.get("NORTHSTAR_ENABLE_LOCAL_INFERENCE") != "1":
        raise ValueError("local_inference_opt_in_missing")
    if os.environ.get("NORTHSTAR_COGVIDEOX_LICENSE_REVIEWED") != "1":
        raise ValueError("license_review_gate_missing")
    return request, policy


def ffprobe(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,width,height,r_frame_rate",
            "-of", "json", str(path),
        ],
        check=True, capture_output=True, text=True, timeout=60,
    )
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video:
        raise RuntimeError("ffprobe found no video stream")
    duration = float(data.get("format", {}).get("duration", 0))
    if duration <= 0:
        raise RuntimeError("ffprobe found invalid duration")
    return {
        "duration_seconds": duration,
        "width": int(video["width"]),
        "height": int(video["height"]),
        "frame_rate": video.get("r_frame_rate"),
        "file_size": int(data.get("format", {}).get("size", path.stat().st_size)),
        "video_codec": video.get("codec_name"),
    }


def generate(request: dict[str, Any]) -> dict[str, Any]:
    import torch
    from diffusers import CogVideoXPipeline
    from diffusers.utils import export_to_video

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    request_id = request["request_id"]
    output_path = (OUTPUT_ROOT / f"{request_id}.mp4").resolve()
    if output_path.parent != OUTPUT_ROOT:
        raise RuntimeError("unsafe_output_path")
    if output_path.exists():
        raise RuntimeError("output_already_exists; use reconciliation rather than overwrite")

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA GPU unavailable; CPU inference is intentionally disabled")
    gpu_name = torch.cuda.get_device_name(0)
    gpu_memory = torch.cuda.get_device_properties(0).total_memory

    repository = os.environ.get("NORTHSTAR_COGVIDEOX_REPOSITORY", DEFAULT_REPOSITORY)
    revision = request["model_revision"]
    started = time.monotonic()
    pipe = CogVideoXPipeline.from_pretrained(
        repository,
        revision=revision,
        torch_dtype=torch.float16,
        use_safetensors=True,
    )
    # Keep the model resident only in this worker process.
    pipe.enable_sequential_cpu_offload()
    pipe.vae.enable_slicing()
    pipe.vae.enable_tiling()

    generator = None
    if request.get("seed") is not None:
        generator = torch.Generator(device="cuda").manual_seed(int(request["seed"]))

    kwargs: dict[str, Any] = {
        "prompt": request["prompt"],
        "num_frames": 49,  # CogVideoX-2B uses 8N+1 frames for this configuration.
        "height": 480,
        "width": 720,
        "num_inference_steps": int(os.environ.get("NORTHSTAR_COGVIDEOX_STEPS", "30")),
        "guidance_scale": float(os.environ.get("NORTHSTAR_COGVIDEOX_GUIDANCE", "6.0")),
    }
    if request.get("negative_prompt"):
        kwargs["negative_prompt"] = request["negative_prompt"]
    if generator is not None:
        kwargs["generator"] = generator

    result = pipe(**kwargs)
    export_to_video(result.frames[0], str(output_path), fps=8)
    metadata = ffprobe(output_path)
    if metadata["width"] != 720 or metadata["height"] != 480:
        raise RuntimeError("output dimensions differ from requested dimensions")

    digest_state = hashlib.sha256()
    with output_path.open("rb") as output_file:
        for chunk in iter(lambda: output_file.read(1024 * 1024), b""):
            digest_state.update(chunk)
    digest = digest_state.hexdigest()
    elapsed = time.monotonic() - started
    receipt = {
        "schema_version": 1,
        "request_id": request_id,
        "model_id": MODEL_ID,
        "model_revision": revision,
        "output_sha256": digest,
        "output_bytes": output_path.stat().st_size,
        "duration_seconds": metadata["duration_seconds"],
        "width": metadata["width"],
        "height": metadata["height"],
        "fps": 8,
        "runtime": "local",
        "publication_allowed": False,
        "training_allowed": False,
    }
    return {
        "receipt": receipt,
        "output_path": str(output_path),
        "technical_metadata": metadata,
        "execution_metadata": {
            "gpu_name": gpu_name,
            "gpu_total_memory_bytes": gpu_memory,
            "elapsed_seconds": elapsed,
            "inference_steps": kwargs["num_inference_steps"],
            "torch_version": torch.__version__,
        },
    }


def main() -> int:
    for raw in sys.stdin.buffer:
        if len(raw) > MAX_LINE_BYTES:
            fail("unknown", "message_too_large", "Input JSON line exceeds 64 KiB")
            continue
        try:
            message = json.loads(raw)
            request, _policy = validate_request(message)
            request_id = request["request_id"]
            emit({
                "message_type": "accepted",
                "protocol_version": PROTOCOL_VERSION,
                "request_id": request_id,
                "worker_id": f"cogvideox-local-{os.getpid()}",
            })
            try:
                result = generate(request)
                emit({
                    "message_type": "completed",
                    "protocol_version": PROTOCOL_VERSION,
                    **result,
                })
            except Exception as exc:
                print(f"Northstar worker error: {exc}", file=sys.stderr)
                traceback.print_exc(file=sys.stderr)
                fail(request_id, "inference_failed", str(exc), retryable=False)
        except Exception as exc:
            fail("unknown", "invalid_request", str(exc), retryable=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
