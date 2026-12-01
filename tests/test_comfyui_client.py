import json
from urllib.error import URLError

import pytest

from mediaos.comfyui_client import (
    ComfyUIBlocked,
    ComfyUIClient,
    ComfyUIConfig,
    ComfyUIServiceError,
)


class FakeResponse:
    def __init__(self, value):
        self.value = json.dumps(value).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.value[:limit]


def test_comfyui_is_disabled_by_default():
    client = ComfyUIClient(ComfyUIConfig())
    with pytest.raises(ComfyUIBlocked, match="disabled"):
        client.status()


def test_comfyui_rejects_non_loopback_urls():
    config = ComfyUIConfig(base_url="http://example.com:8188", diagnostics_enabled=True)
    with pytest.raises(ComfyUIBlocked, match="loopback"):
        ComfyUIClient(config).status()


def test_comfyui_status_is_read_only_and_reports_queue():
    calls = []

    def opener(request, timeout):
        calls.append((request.full_url, request.get_method()))
        if request.full_url.endswith("/system_stats"):
            return FakeResponse({"devices": [{"name": "Test GPU"}]})
        return FakeResponse({"queue_running": [["one"]], "queue_pending": [["two"], ["three"]]})

    client = ComfyUIClient(ComfyUIConfig(diagnostics_enabled=True), opener=opener)
    result = client.status()
    assert result["connected"] is True
    assert result["execution_enabled"] is False
    assert result["workflow_submission_enabled"] is False
    assert result["queue_running"] == 1
    assert result["queue_pending"] == 2
    assert all(method == "GET" for _, method in calls)
    assert len(calls) == 2


def test_comfyui_invalid_json_is_reported():
    client = ComfyUIClient(
        ComfyUIConfig(diagnostics_enabled=True),
        opener=lambda *args, **kwargs: FakeResponse(["not", "an", "object"]),
    )
    with pytest.raises(ComfyUIServiceError, match="unexpected"):
        client.status()
