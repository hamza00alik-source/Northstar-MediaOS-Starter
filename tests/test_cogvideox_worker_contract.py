import importlib.util
from pathlib import Path

import pytest

MODULE_PATH = Path(__file__).parents[1] / "workers" / "cogvideox_worker.py"
SPEC = importlib.util.spec_from_file_location("cogvideox_worker", MODULE_PATH)
worker = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(worker)


def valid_message():
    return {
        "message_type": "generate",
        "protocol_version": 1,
        "request": {
            "schema_version": 1,
            "request_id": "northstar-run-1-shot-1",
            "model_id": "cogvideox-2b",
            "model_revision": "0123456789abcdef0123456789abcdef01234567",
            "modality": "text_to_video",
            "prompt": "Cinematic macro footage of pink rock salt crystals",
            "negative_prompt": "text, logos, watermark",
            "duration_seconds": 6,
            "width": 720,
            "height": 480,
            "fps": 8,
            "seed": 42,
        },
        "policy": {
            "runtime": "local",
            "model_enabled": True,
            "generation_allowed": True,
            "license_reviewed": True,
            "cost_approved": False,
            "external_generation_confirmed": False,
        },
    }


def enable_local_gates(monkeypatch):
    monkeypatch.setenv("NORTHSTAR_ENABLE_LOCAL_INFERENCE", "1")
    monkeypatch.setenv("NORTHSTAR_COGVIDEOX_LICENSE_REVIEWED", "1")


def test_worker_rejects_generation_when_opt_in_missing(monkeypatch):
    monkeypatch.delenv("NORTHSTAR_ENABLE_LOCAL_INFERENCE", raising=False)
    monkeypatch.setenv("NORTHSTAR_COGVIDEOX_LICENSE_REVIEWED", "1")
    with pytest.raises(ValueError, match="local_inference_opt_in_missing"):
        worker.validate_request(valid_message())


def test_worker_rejects_unreviewed_license(monkeypatch):
    monkeypatch.setenv("NORTHSTAR_ENABLE_LOCAL_INFERENCE", "1")
    monkeypatch.delenv("NORTHSTAR_COGVIDEOX_LICENSE_REVIEWED", raising=False)
    with pytest.raises(ValueError, match="license_review_gate_missing"):
        worker.validate_request(valid_message())


def test_worker_accepts_explicit_local_opt_in(monkeypatch):
    enable_local_gates(monkeypatch)
    request, policy = worker.validate_request(valid_message())
    assert request["model_id"] == "cogvideox-2b"
    assert policy["runtime"] == "local"


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("runtime", "hosted", "hosted_runtime_not_supported"),
        ("model_enabled", False, "model_disabled_by_policy"),
        ("generation_allowed", False, "generation_not_allowed_by_policy"),
        ("license_reviewed", False, "model_license_not_reviewed"),
    ],
)
def test_worker_fails_closed_on_policy(field, value, error, monkeypatch):
    enable_local_gates(monkeypatch)
    message = valid_message()
    message["policy"][field] = value
    with pytest.raises(ValueError, match=error):
        worker.validate_request(message)


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("duration_seconds", 8, "requires_6_second"),
        ("width", 1024, "requires_720x480"),
        ("fps", 24, "requires_720x480"),
        ("modality", "image_to_video", "unsupported_modality"),
        ("model_id", "other-model", "unsupported_model"),
    ],
)
def test_worker_rejects_unsupported_model_settings(field, value, error, monkeypatch):
    enable_local_gates(monkeypatch)
    message = valid_message()
    message["request"][field] = value
    with pytest.raises(ValueError, match=error):
        worker.validate_request(message)


def test_worker_rejects_unpinned_revision(monkeypatch):
    enable_local_gates(monkeypatch)
    message = valid_message()
    message["request"]["model_revision"] = "main"
    with pytest.raises(ValueError, match="immutable"):
        worker.validate_request(message)


def test_worker_rejects_path_traversal_request_id(monkeypatch):
    enable_local_gates(monkeypatch)
    message = valid_message()
    message["request"]["request_id"] = "../escape"
    with pytest.raises(ValueError, match="invalid_request_id"):
        worker.validate_request(message)
