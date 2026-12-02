import hashlib
import json
from pathlib import Path

import pytest

from workers import supervisor


def request_message():
    return {
        "message_type": "generate",
        "protocol_version": 1,
        "request": {"request_id": "run-1-shot-1"},
        "policy": {"runtime": "local"},
    }


def fake_worker_script(path: Path, *, output_relative="run-1-shot-1.mp4", bad_sha=False, rights=False):
    payload = b"fake-video-bytes"
    digest = hashlib.sha256(payload).hexdigest()
    if bad_sha:
        digest = "0" * 64
    output_literal = repr(output_relative)
    script = f"""
import hashlib, json, os
from pathlib import Path
msg = json.loads(input())
rid = msg["request"]["request_id"]
root = Path(os.environ["NORTHSTAR_OUTPUT_DIR"])
out = (root / {output_literal}).resolve()
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes({payload!r})
receipt = {{
 "schema_version": 1, "request_id": rid, "model_id": "cogvideox-2b",
 "model_revision": "0123456789abcdef0123456789abcdef01234567",
 "output_sha256": {digest!r}, "output_bytes": len({payload!r}),
 "duration_seconds": 6.125, "width": 720, "height": 480, "fps": 8,
 "runtime": "local", "publication_allowed": {rights!r},
 "training_allowed": False
}}
print(json.dumps({{"message_type":"accepted","protocol_version":1,"request_id":rid,"worker_id":"fake"}}))
print(json.dumps({{"message_type":"completed","protocol_version":1,"receipt":receipt,"output_path":str(out)}}))
"""
    path.write_text(script)


def test_supervisor_runs_worker_and_verifies_artifact(tmp_path, monkeypatch):
    script = tmp_path / "fake_worker.py"
    fake_worker_script(script)
    monkeypatch.setattr(supervisor, "probe_video", lambda path: {
        "duration_seconds": 6.125, "width": 720, "height": 480,
        "frame_rate": "8/1", "codec": "h264", "file_size": path.stat().st_size,
    })
    result = supervisor.run_generation(script, request_message(), tmp_path / "out")
    assert result["receipt"]["request_id"] == "run-1-shot-1"
    assert Path(result["output_path"]).is_file()
    assert result["technical_metadata"]["width"] == 720


def test_supervisor_rejects_output_hash_mismatch(tmp_path, monkeypatch):
    script = tmp_path / "fake_worker.py"
    fake_worker_script(script, bad_sha=True)
    monkeypatch.setattr(supervisor, "probe_video", lambda path: {})
    with pytest.raises(supervisor.WorkerExecutionError, match="SHA-256"):
        supervisor.run_generation(script, request_message(), tmp_path / "out")


def test_supervisor_rejects_output_path_escape(tmp_path, monkeypatch):
    script = tmp_path / "fake_worker.py"
    fake_worker_script(script, output_relative="../escaped.mp4")
    monkeypatch.setattr(supervisor, "probe_video", lambda path: {})
    with pytest.raises(supervisor.WorkerExecutionError, match="escaped"):
        supervisor.run_generation(script, request_message(), tmp_path / "out")


def test_supervisor_rejects_worker_granting_publication_rights(tmp_path, monkeypatch):
    script = tmp_path / "fake_worker.py"
    fake_worker_script(script, rights=True)
    monkeypatch.setattr(supervisor, "probe_video", lambda path: {})
    with pytest.raises(supervisor.WorkerExecutionError, match="grant"):
        supervisor.run_generation(script, request_message(), tmp_path / "out")


def test_supervisor_rejects_wrong_protocol_before_launch(tmp_path):
    script = tmp_path / "does-not-need-to-exist.py"
    message = request_message()
    message["protocol_version"] = 2
    with pytest.raises(ValueError, match="protocol"):
        supervisor.run_generation(script, message, tmp_path / "out")


def test_supervisor_rejects_invalid_timeout(tmp_path):
    with pytest.raises(ValueError, match="timeout"):
        supervisor.run_generation("unused.py", request_message(), tmp_path / "out", timeout_seconds=0)


def test_supervisor_rejects_output_root_override(tmp_path):
    script = tmp_path / "unused.py"
    with pytest.raises(ValueError, match="controlled"):
        supervisor.run_generation(
            script, request_message(), tmp_path / "out",
            extra_env={"NORTHSTAR_OUTPUT_DIR": "/tmp/other"},
        )
