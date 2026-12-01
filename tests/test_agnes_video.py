import json
import pytest

from mediaos.agnes_video import AgnesBlocked, AgnesConfig, AgnesServiceError, AgnesVideoClient


class FakeResponse:
    def __init__(self, body):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return self.body


def allowed_config(**changes):
    values = dict(
        base_url="http://127.0.0.1:8765",
        enabled=True,
        terms_reviewed=True,
        commercial_use_allowed=True,
        user_approved=True,
        tts_enabled=True,
        tts_terms_reviewed=True,
        tts_commercial_use_allowed=True,
    )
    values.update(changes)
    return AgnesConfig(**values)


def test_agnes_adapter_is_disabled_by_default():
    with pytest.raises(AgnesBlocked, match="disabled"):
        AgnesVideoClient(AgnesConfig()).create_text_to_video("A salt mine")


def test_agnes_adapter_rejects_non_loopback_hosts():
    config = allowed_config(base_url="https://example.com")
    with pytest.raises(AgnesBlocked, match="loopback"):
        AgnesVideoClient(config).get_task("abc")


def test_agnes_adapter_requires_all_approval_gates():
    config = allowed_config(user_approved=False)
    with pytest.raises(AgnesBlocked, match="approval"):
        AgnesVideoClient(config).get_task("abc")


def test_create_video_posts_documented_simple_task_and_returns_id():
    captured = {}
    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["method"] = request.method
        captured["body"] = request.data.decode("utf-8")
        return FakeResponse(json.dumps({"task_id": "task-123"}).encode())
    client = AgnesVideoClient(allowed_config(), opener=opener)
    assert client.create_text_to_video("Salt crystals in warm light", 8) == "task-123"
    assert captured["url"].endswith("/api/tasks/simple")
    assert captured["method"] == "POST"
    assert 'name="duration"\r\n\r\n8' in captured["body"]
    assert "Salt crystals in warm light" in captured["body"]


def test_create_video_rejects_unsupported_duration():
    client = AgnesVideoClient(allowed_config(), opener=lambda *a, **k: None)
    with pytest.raises(ValueError, match="duration"):
        client.create_text_to_video("A salt mine", 7)


def test_status_and_download_use_documented_endpoints():
    seen = []
    def opener(request, timeout):
        seen.append(request.full_url)
        if request.full_url.endswith("/api/tasks/abc"):
            return FakeResponse(b'{"status":"completed"}')
        return FakeResponse(b"0000ftypisommock-mp4")
    client = AgnesVideoClient(allowed_config(), opener=opener)
    assert client.get_task("abc")["status"] == "completed"
    assert client.download_video("abc").startswith(b"0000ftyp")
    assert seen == [
        "http://127.0.0.1:8765/api/tasks/abc",
        "http://127.0.0.1:8765/api/video/abc",
    ]


def test_task_identifier_cannot_change_api_path():
    client = AgnesVideoClient(allowed_config(), opener=lambda *a, **k: None)
    with pytest.raises(ValueError, match="identifier"):
        client.get_task("../other")

def test_tts_is_separately_blocked_until_terms_and_commercial_rights_are_confirmed():
    config = allowed_config(tts_terms_reviewed=False)
    client = AgnesVideoClient(config, opener=lambda *a, **k: None)
    with pytest.raises(AgnesBlocked, match="TTS service terms"):
        client.create_narrated_manuscript("A short product story.")


def test_create_narrated_manuscript_posts_exact_script_with_tts_and_subtitles():
    captured = {}
    def opener(request, timeout):
        captured["url"] = request.full_url
        captured["body"] = request.data.decode("utf-8")
        return FakeResponse(json.dumps({"task_id": "manuscript-42"}).encode())
    client = AgnesVideoClient(allowed_config(), opener=opener)
    script = "First scene.\\nSecond scene.\\nDiscover more."
    assert client.create_narrated_manuscript(script, 8) == "manuscript-42"
    assert captured["url"].endswith("/api/tasks/manuscript")
    assert "First scene." in captured["body"]
    assert 'name="audio_enabled"\\r\\n\\r\\ntrue' in captured["body"]
    assert 'name="subtitle_enabled"\\r\\n\\r\\ntrue' in captured["body"]
    assert 'name="audio_voice"\\r\\n\\r\\nen-US-AriaNeural' in captured["body"]
