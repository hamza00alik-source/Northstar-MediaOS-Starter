from fastapi.testclient import TestClient

from mediaos import api


def test_agnes_video_endpoint_requires_explicit_external_confirmation(monkeypatch):
    monkeypatch.setenv("AGNES_API_KEY", "test-secret")
    monkeypatch.setenv("MEDIAOS_AGNES_CLOUD_ENABLED", "true")
    monkeypatch.setenv("MEDIAOS_AGNES_TERMS_REVIEWED", "true")
    monkeypatch.setenv("MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED", "true")
    client = TestClient(api.app)
    response = client.post("/providers/agnes/video", json={
        "prompt": "A cinematic shot of a salt mine"
    })
    assert response.status_code == 403
    assert "Explicit confirmation" in response.json()["detail"]


def test_agnes_video_endpoint_submits_confirmed_job(monkeypatch):
    class FakeClient:
        def create_video(self, prompt, **kwargs):
            assert prompt == "A cinematic shot of a salt mine"
            assert kwargs["confirm_external_generation"] is True
            assert kwargs["seconds"] == 8
            return {"provider": "agnes", "video_id": "vid-test", "status": "queued"}

    monkeypatch.setattr(api, "AgnesCloudVideoClient", FakeClient)
    client = TestClient(api.app)
    response = client.post("/providers/agnes/video", json={
        "prompt": "A cinematic shot of a salt mine",
        "seconds": 8,
        "confirm_external_generation": True
    })
    assert response.status_code == 200
    assert response.json()["video_id"] == "vid-test"


def test_agnes_video_endpoint_validates_reference_count():
    client = TestClient(api.app)
    response = client.post("/providers/agnes/video", json={
        "prompt": "Keep this character consistent",
        "mode": "reference",
        "reference_images": [f"https://cdn.example.com/{i}.png" for i in range(6)],
        "confirm_external_generation": True
    })
    assert response.status_code == 422
