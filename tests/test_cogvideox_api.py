from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from mediaos import api
from mediaos.cogvideox import CogVideoXBlocked


def loopback_request():
    return SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))


def test_local_cogvideox_endpoint_requires_explicit_confirmation():
    request = api.CogVideoXGenerateRequest(prompt="A red kite flying over a beach")
    with pytest.raises(HTTPException) as error:
        api.generate_local_cogvideox(request, loopback_request())
    assert error.value.status_code == 409


def test_local_cogvideox_endpoint_remains_disabled_until_hardware_verified(monkeypatch):
    captured = {}

    def fake_generate(prompt, *, config):
        captured["prompt"] = prompt
        captured["config"] = config
        return {"generation_mode": "local_neural_text_to_video", "hosted_inference": False}

    monkeypatch.setattr(api, "generate_video", fake_generate)
    request = api.CogVideoXGenerateRequest(
        prompt="A red kite flying over a beach",
        confirm_local_generation=True,
        device="cpu",
    )
    with pytest.raises(HTTPException) as error:
        api.generate_local_cogvideox(request, loopback_request())
    assert error.value.status_code == 403
    assert "disabled" in error.value.detail
    assert captured == {}


def test_local_cogvideox_endpoint_returns_blocked_device_error(monkeypatch):
    def blocked(*args, **kwargs):
        raise CogVideoXBlocked("CPU mode requires explicit opt-in")

    monkeypatch.setattr(api, "generate_video", blocked)
    request = api.CogVideoXGenerateRequest(
        prompt="A red kite flying over a beach",
        confirm_local_generation=True,
    )
    with pytest.raises(HTTPException) as error:
        api.generate_local_cogvideox(request, loopback_request())
    assert error.value.status_code == 403


def test_local_cogvideox_endpoint_rejects_non_loopback_clients():
    request = api.CogVideoXGenerateRequest(
        prompt="A red kite flying over a beach",
        confirm_local_generation=True,
    )
    remote = SimpleNamespace(client=SimpleNamespace(host="192.168.1.20"))
    with pytest.raises(HTTPException) as error:
        api.generate_local_cogvideox(request, remote)
    assert error.value.status_code == 403


def test_registry_allows_generation_but_not_publication_or_training():
    from mediaos.model_registry import (
        ModelRegistryError,
        assert_model_generation_allowed,
        get_model,
    )

    model = get_model("cogvideox-2b")
    assert model is not None
    assert_model_generation_allowed(
        model, confirm=True, territory="Pakistan",
        publication=False, training=False,
    )
    with pytest.raises(ModelRegistryError, match="Publication rights"):
        assert_model_generation_allowed(
            model, confirm=True, territory="Pakistan", publication=True
        )
    with pytest.raises(ModelRegistryError, match="Training use"):
        assert_model_generation_allowed(
            model, confirm=True, territory="Pakistan", training=True
        )
