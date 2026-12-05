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


def test_longform_agnes_flash_submission_persists_each_video_id(monkeypatch):
    from uuid import uuid4
    from mediaos.models import ApprovalState, ProductionRun, StoryDraft, StoryboardShot

    product_id = uuid4()
    run = ProductionRun(
        product_id=product_id,
        story_draft_id=uuid4(),
        job_id=uuid4(),
        stage="visual_assets_required",
        visual_plan={"scenes": [{"duration_seconds": 8, "prompt": "A cinematic close-up of Himalayan pink salt crystals"}]},
    )
    draft = StoryDraft(
        id=run.story_draft_id,
        product_id=product_id,
        title="Salt origins",
        angle="A documentary story",
        source_fact="Salt is sourced from Pakistan.",
        hook="A journey from mine to market",
        script="A short documentary about salt.",
        target_duration_seconds=8,
        storyboard=[StoryboardShot(
            shot_number=1, start_seconds=0, duration_seconds=8,
            voiceover="A journey from mine to market",
            visual_prompt="A cinematic close-up of Himalayan pink salt crystals",
        )],
        status=ApprovalState.APPROVED,
    )

    class FakeStore:
        def get(self, kind, key):
            return {"runs": run, "drafts": draft}.get(kind)
        def save(self, kind, value):
            return value

    class FakeConfig:
        def assert_allowed(self, **kwargs):
            assert kwargs["confirm"] is True

    class FakeClient:
        config = FakeConfig()
        def create_video(self, prompt, **kwargs):
            assert prompt.startswith("A cinematic")
            assert kwargs["confirm_external_generation"] is True
            return {"video_id": "agnes-video-123"}

    monkeypatch.setattr(api, "store", FakeStore())
    monkeypatch.setattr(api, "AgnesCloudVideoClient", FakeClient)
    response = api.submit_run_agnes_flash_video(
        run.id,
        api.AgnesFlashSceneVideoRequest(confirm_external_generation=True),
    )
    assert response["provider"] == "agnes-video-2.5-flash"
    assert response["submitted_count"] == 1
    assert run.video_workflow_mode == "agnes_flash"
    assert run.video_scenes[0].provider_task_id == "agnes-video-123"
