"""Safe subprocess supervisor for isolated Northstar generation workers.

No shell is used. The supervisor validates protocol messages, confines output
paths to a configured directory, and verifies output bytes against the receipt.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


class WorkerExecutionError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe_video(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size:stream=codec_type,width,height,r_frame_rate,codec_name",
            "-of", "json", str(path),
        ],
        check=True, capture_output=True, text=True, timeout=60,
    )
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    if video is None:
        raise WorkerExecutionError("output has no video stream")
    duration = float(data.get("format", {}).get("duration", 0))
    if duration <= 0:
        raise WorkerExecutionError("output duration is invalid")
    return {
        "duration_seconds": duration,
        "width": int(video["width"]),
        "height": int(video["height"]),
        "frame_rate": video.get("r_frame_rate"),
        "codec": video.get("codec_name"),
        "file_size": int(data.get("format", {}).get("size", path.stat().st_size)),
    }


def run_generation(
    worker_script: str | Path,
    message: dict[str, Any],
    output_root: str | Path,
    *,
    timeout_seconds: int = 3600,
    extra_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    if timeout_seconds < 1 or timeout_seconds > 86_400:
        raise ValueError("timeout_seconds must be between 1 and 86400")
    if message.get("message_type") != "generate":
        raise ValueError("only generate messages are accepted")
    request = message.get("request")
    if not isinstance(request, dict):
        raise ValueError("request object is required")
    request_id = request.get("request_id")
    if not isinstance(request_id, str) or not request_id:
        raise ValueError("request_id is required")
    if message.get("protocol_version") != 1:
        raise ValueError("unsupported worker protocol")
    if extra_env and "NORTHSTAR_OUTPUT_DIR" in extra_env:
        raise ValueError("output directory is controlled by supervisor")

    root = Path(output_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    script = Path(worker_script).resolve()
    if not script.is_file():
        raise FileNotFoundError(script)

    env = os.environ.copy()
    env["NORTHSTAR_OUTPUT_DIR"] = str(root)
    if extra_env:
        # Never permit callers to redirect the artifact root via extra_env.
        if "NORTHSTAR_OUTPUT_DIR" in extra_env:
            raise ValueError("output directory is controlled by supervisor")
        env.update(extra_env)

    try:
        completed = subprocess.run(
            [sys.executable, str(script)],
            input=json.dumps(message, separators=(",", ":")) + "\n",
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise WorkerExecutionError("generation worker timed out") from exc

    if completed.returncode != 0:
        raise WorkerExecutionError(
            f"worker exited with code {completed.returncode}: {completed.stderr[-2000:]}"
        )

    protocol_messages: list[dict[str, Any]] = []
    for line in completed.stdout.splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise WorkerExecutionError("worker emitted malformed JSON") from exc
        if not isinstance(item, dict) or item.get("protocol_version") != 1:
            raise WorkerExecutionError("worker emitted unsupported protocol response")
        protocol_messages.append(item)

    if len(protocol_messages) != 2:
        raise WorkerExecutionError("expected exactly accepted and terminal worker messages")
    accepted, terminal = protocol_messages
    if accepted.get("message_type") != "accepted" or accepted.get("request_id") != request_id:
        raise WorkerExecutionError("worker acceptance does not match submitted request")
    if terminal.get("request_id") not in (None, request_id):
        raise WorkerExecutionError("worker terminal response does not match submitted request")
    if terminal.get("message_type") == "failed":
        raise WorkerExecutionError(
            f"worker failed ({terminal.get('error_code', 'unknown')}): "
            f"{terminal.get('message', '')}"
        )
    if terminal.get("message_type") != "completed":
        raise WorkerExecutionError("worker did not return a completed response")

    receipt = terminal.get("receipt")
    output_path_raw = terminal.get("output_path")
    if not isinstance(receipt, dict) or not isinstance(output_path_raw, str):
        raise WorkerExecutionError("completed response is missing receipt or output path")
    if receipt.get("request_id") != request_id:
        raise WorkerExecutionError("receipt request ID does not match request")
    output_path = Path(output_path_raw).resolve()
    try:
        output_path.relative_to(root)
    except ValueError as exc:
        raise WorkerExecutionError("worker output path escaped configured artifact directory") from exc
    if not output_path.is_file() or output_path.stat().st_size <= 0:
        raise WorkerExecutionError("worker output file is missing or empty")

    actual_sha = sha256_file(output_path)
    if receipt.get("output_sha256") != actual_sha:
        raise WorkerExecutionError("output SHA-256 does not match worker receipt")
    if int(receipt.get("output_bytes", -1)) != output_path.stat().st_size:
        raise WorkerExecutionError("output size does not match worker receipt")
    if receipt.get("publication_allowed") is not False or receipt.get("training_allowed") is not False:
        raise WorkerExecutionError("worker receipt attempted to grant publication or training rights")

    technical = probe_video(output_path)
    if technical["width"] != int(receipt.get("width", -1)):
        raise WorkerExecutionError("video width differs from generation receipt")
    if technical["height"] != int(receipt.get("height", -1)):
        raise WorkerExecutionError("video height differs from generation receipt")
    return {
        "receipt": receipt,
        "output_path": str(output_path),
        "technical_metadata": technical,
        "worker_stderr": completed.stderr[-2000:],
    }
