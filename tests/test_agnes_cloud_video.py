import json
from urllib.parse import urlparse, parse_qs

import pytest

from mediaos.agnes_cloud_video import (
    AgnesCloudBlocked,
    AgnesCloudConfig,
    AgnesCloudServiceError,
    AgnesCloudVideoClient,
)


class FakeResponse:
    def __init__(self, body, headers=None):
        self.body = body
        self.headers = headers or {}
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, size=-1):
        return self.body if size < 0 else self.body[:size]


def allowed_config(**changes):
    values = dict(
        api_key="test-secret",
        base_url="https://apihub.agnes-ai.com/v1",
        enabled=True,
        terms_reviewed=True,
        commercial_use_allowed=True,
    )
    values.update(changes)
    return AgnesCloudConfig(**values)


def test_cloud_client_is_disabled_by_default():
    client = AgnesCloudVideoClient(AgnesCloudConfig(api_key="secret"))
    with pytest.raises(AgnesCloudBlocked, match="confirmation"):
        client.create_video("A cinematic mountain sunrise", confirm_external_generation=False)


def test_cloud_client_requires_key_and_terms():
    with pytest.raises(AgnesCloudBlocked, match="AGNES_API_KEY"):
        AgnesCloudVideoClient(allowed_config(api_key="")).create_video(
            "A cinematic mountain sunrise", confirm_external_generation=True
        )
    with pytest.raises(AgnesCloudBlocked, match="terms"):
        AgnesCloudVideoClient(allowed_config(terms_reviewed=False)).create_video(
            "A cinematic mountain sunrise", confirm_external_generation=True
        )


def test_text_to_video_uses_documented_flash_endpoint_and_auth():
    captured = {}
    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.method
        captured["headers"] = dict(request.header_items())
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse(b'{"video_id":"vid-123","status":"queued"}')

    client = AgnesCloudVideoClient(allowed_config(), opener=opener)
    result = client.create_video(
        "A slow cinematic shot of Himalayan pink salt crystals",
        seconds=8, confirm_external_generation=True,
    )
    assert captured["url"] == "https://apihub.agnes-ai.com/v1/videos"
    assert captured["method"] == "POST"
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
    assert captured["body"]["model"] == "agnes-video-2.5-flash"
    assert captured["body"]["size"] == "720P"
    assert captured["body"]["seconds"] == "8"
    assert result["video_id"] == "vid-123"


def test_reference_video_uses_images_and_rejects_more_than_five():
    captured = {}
    def opener(request, timeout):
        captured["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse(b'{"video_id":"vid-ref"}')
    client = AgnesCloudVideoClient(allowed_config(), opener=opener)
    client.create_video(
        "Keep the same character from the reference image.",
        mode="reference", images=["https://cdn.example.com/character.png"],
        confirm_external_generation=True,
    )
    assert captured["body"]["images"] == ["https://cdn.example.com/character.png"]
    with pytest.raises(ValueError, match="five"):
        client.create_video(
            "Too many references", mode="reference",
            images=[f"https://cdn.example.com/{i}.png" for i in range(6)],
            confirm_external_generation=True,
        )


def test_reference_and_keyframe_modes_validate_inputs():
    client = AgnesCloudVideoClient(allowed_config(), opener=lambda *a, **k: FakeResponse(b'{"video_id":"x"}'))
    with pytest.raises(ValueError, match="requires images"):
        client.create_video("reference", mode="reference", confirm_external_generation=True)
    with pytest.raises(ValueError, match="requires a first_frame"):
        client.create_video("keyframe", mode="keyframe", confirm_external_generation=True)
    with pytest.raises(ValueError, match="HTTPS"):
        client.create_video(
            "reference", mode="reference", images=["file:///private/image.png"],
            confirm_external_generation=True,
        )


def test_polling_uses_video_id_and_model_name():
    captured = {}
    def opener(request, timeout):
        captured["url"] = request.full_url
        return FakeResponse(b'{"status":"completed","url":"https://cdn.example.com/result.mp4"}')
    client = AgnesCloudVideoClient(allowed_config(), opener=opener)
    result = client.get_video("vid-123", confirm_external_generation=True)
    query = parse_qs(urlparse(captured["url"]).query)
    assert query == {"video_id": ["vid-123"], "model_name": ["agnes-video-2.5-flash"]}
    assert result["status"] == "completed"
    assert result["url"] == "https://cdn.example.com/result.mp4"


def test_invalid_video_id_is_rejected_before_network_call():
    client = AgnesCloudVideoClient(allowed_config(), opener=lambda *a, **k: None)
    with pytest.raises(ValueError, match="video_id"):
        client.get_video("../other", confirm_external_generation=True)



def test_create_response_accepts_documented_id_fallback():
    client = AgnesCloudVideoClient(
        allowed_config(),
        opener=lambda *a, **k: FakeResponse(b'{"id":"legacy-video-id","status":"queued"}'),
    )
    result = client.create_video(
        "A mountain sunrise", confirm_external_generation=True
    )
    assert result["video_id"] == "legacy-video-id"


def test_poll_response_accepts_video_url_alias():
    client = AgnesCloudVideoClient(
        allowed_config(),
        opener=lambda *a, **k: FakeResponse(b'{"status":"completed","video_url":"https://platform-outputs.agnes-ai.space/videos/result.mp4"}'),
    )
    result = client.get_video("vid-123", confirm_external_generation=True)
    assert result["url"] == "https://platform-outputs.agnes-ai.space/videos/result.mp4"


def test_download_video_requires_agnes_cdn_and_valid_mp4():
    mp4 = bytes.fromhex("000000186674797069736f6d") + bytes(16)
    client = AgnesCloudVideoClient(
        allowed_config(),
        opener=lambda *a, **k: FakeResponse(mp4, {"Content-Length": str(len(mp4))}),
    )
    result = client.download_video(
        "https://platform-outputs.agnes-ai.space/videos/result.mp4"
    )
    assert result == mp4
    with pytest.raises(ValueError, match="Agnes output CDN"):
        client.download_video("https://example.com/result.mp4")
    with pytest.raises(ValueError, match="Agnes output CDN"):
        client.download_video("http://platform-outputs.agnes-ai.space/result.mp4")
