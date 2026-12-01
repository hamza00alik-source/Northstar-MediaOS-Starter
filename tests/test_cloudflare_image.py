import base64
import json
from io import BytesIO
from urllib.request import Request

import pytest

from mediaos.cloudflare_image import (
    CloudflareConfig,
    CloudflareProviderBlocked,
    CloudflareWorkersAIImageProvider,
)


def allowed_config(**overrides):
    values = dict(
        account_id="account-test",
        api_token="token-test",
        enabled=True,
        free_plan_confirmed=True,
        terms_approved=True,
        user_approved=True,
    )
    values.update(overrides)
    return CloudflareConfig(**values)


@pytest.mark.parametrize(
    "override",
    [
        {"enabled": False},
        {"free_plan_confirmed": False},
        {"terms_approved": False},
        {"user_approved": False},
        {"api_token": ""},
        {"account_id": ""},
    ],
)
def test_provider_fails_closed_before_network_call(override):
    called = []
    provider = CloudflareWorkersAIImageProvider(
        allowed_config(**override),
        opener=lambda *args, **kwargs: called.append(True),
    )
    with pytest.raises(CloudflareProviderBlocked):
        provider.generate("A premium salt product photograph")
    assert called == []


def test_generate_builds_request_and_returns_image_bytes():
    image = b"fake-png-bytes"

    class FakeResponse(BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

    captured = {}

    def fake_open(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        payload = {"result": {"image": base64.b64encode(image).decode("ascii")}}
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    provider = CloudflareWorkersAIImageProvider(allowed_config(), opener=fake_open)
    job_id = provider.generate("Photorealistic Himalayan pink salt crystals", "text, watermark")
    request = captured["request"]
    assert isinstance(request, Request)
    assert request.full_url.endswith("/ai/run/@cf/black-forest-labs/flux-1-schnell")
    assert request.get_header("Authorization") == "Bearer token-test"
    sent = json.loads(request.data.decode("utf-8"))
    assert "Himalayan pink salt" in sent["prompt"]
    assert "Avoid: text, watermark" in sent["prompt"]
    assert provider.status(job_id) == "completed"
    assert provider.fetch_result(job_id) == image


def test_references_are_rejected_before_network_call():
    called = []
    provider = CloudflareWorkersAIImageProvider(
        allowed_config(), opener=lambda *args, **kwargs: called.append(True)
    )
    with pytest.raises(ValueError, match="does not accept reference images"):
        provider.generate("prompt", references=["/tmp/reference.png"])
    assert called == []


def test_empty_prompt_is_rejected():
    provider = CloudflareWorkersAIImageProvider(allowed_config())
    with pytest.raises(ValueError, match="must not be empty"):
        provider.generate("   ")


def test_missing_result_is_not_fetched():
    provider = CloudflareWorkersAIImageProvider(allowed_config())
    with pytest.raises(KeyError):
        provider.fetch_result("unknown")
