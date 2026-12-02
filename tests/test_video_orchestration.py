from pathlib import Path

from fastapi.testclient import TestClient

from mediaos import api
from mediaos.repository import Repository


class FakeAgnesConfig:
    def assert_allowed(self):
        return None
    def assert_tts_allowed(self):
        return None


class FakeAgnesClient:
    def __init__(self):
        self.config = FakeAgnesConfig()
        self.created = []
        self.downloaded = []

    def create_text_to_video(self, prompt, duration_seconds):
        task_id = f"agnes-{len(self.created) + 1}"
        self.created.append((task_id, prompt, duration_seconds))
        return task_id

    def assert_tts_allowed(self):
        return None

    def create_narrated_manuscript(self, manuscript_text, video_duration, voice, style):
        self.manuscript = (manuscript_text, video_duration, voice, style)
        return "agnes-manuscript-1"

    def get_task(self, task_id):
        return {"status": "completed"}

    def download_video(self, task_id):
        self.downloaded.append(task_id)
        return b"fake-mp4-data"


def make_approved_run(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "video-run.sqlite3"))
    client = TestClient(api.app)
    product = client.post("/products", json={
        "name": "Himalayan pink salt",
        "verified_facts": ["A verified product fact."]
    }).json()
    run = client.post("/orchestration/runs", json={
        "product_id": product["id"], "duration_seconds": 25
    }).json()
    approved = client.patch(
        f"/story-engine/drafts/{run['story_draft_id']}/approval",
        json={"decision": "approved"}
    )
    assert approved.status_code == 200
    advanced = client.post(f"/orchestration/runs/{run['id']}/advance")
    assert advanced.status_code == 200
    return client, advanced.json()


def test_video_submission_stays_blocked_without_provider_policy(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    monkeypatch.delenv("MEDIAOS_AGNES_ENABLED", raising=False)
    monkeypatch.delenv("MEDIAOS_AGNES_TERMS_REVIEWED", raising=False)
    monkeypatch.delenv("MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED", raising=False)
    monkeypatch.delenv("MEDIAOS_AGNES_USER_APPROVED", raising=False)
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: __import__(
        "mediaos.agnes_video", fromlist=["AgnesVideoClient"]
    ).AgnesVideoClient())
    response = client.post(
        f"/orchestration/runs/{run['id']}/submit-video",
        json={"confirm_external_generation": True}
    )
    assert response.status_code == 403
    assert "disabled" in response.json()["detail"]


def test_video_run_persists_tasks_downloads_and_assembles_without_publishing(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    monkeypatch.setattr(api, "inspect_video_file", lambda *a, **k: {
        "quality_status": "passed", "quality_notes": "Test fixture passed mocked FFprobe checks.",
        "metadata": {"duration_seconds": 25.0, "width": 1280, "height": 720, "has_audio": False}
    })
    monkeypatch.setenv("MEDIAOS_VIDEO_DIR", str(tmp_path / "video-output"))

    submitted = client.post(
        f"/orchestration/runs/{run['id']}/submit-video",
        json={"confirm_external_generation": True}
    )
    assert submitted.status_code == 200
    payload = submitted.json()
    assert payload["submitted_count"] == 3
    assert [item["status"] for item in payload["scenes"]] == ["submitted"] * 3
    assert all(item[2] in {8, 10} for item in fake.created)

    def fake_assemble(clips, output_path, subtitle_path, **kwargs):
        Path(output_path).write_bytes(b"assembled-mp4")
        return {
            "output_path": str(output_path),
            "clip_count": len(clips),
            "subtitle_burned_in": True,
            "audio_included": kwargs.get("audio_path") is not None,
            "renderer": "test",
            "output_bytes": 13,
        }

    monkeypatch.setattr(api, "assemble_video_clips", fake_assemble)
    polled = client.post(f"/orchestration/runs/{run['id']}/poll-video")
    assert polled.status_code == 200
    result = polled.json()
    assert result["status"] == "completed"
    assert result["stage"] == "video_ready_for_rights_review"
    assert len(fake.downloaded) == 3
    assert Path(result["final_video_path"]).is_file()
    assert Path(result["subtitle_path"]).is_file()

    assets = client.get(f"/assets?job_id={run['job_id']}").json()
    video_assets = [item for item in assets if item["asset_type"] == "video_file"]
    assert len(video_assets) == 1
    assert video_assets[0]["approval"] == "pending"
    assert video_assets[0]["provenance"]["publication_allowed"] is False
    assert video_assets[0]["provenance"]["status"] == "unreviewed"

    download = client.get(f"/orchestration/runs/{run['id']}/video")
    assert download.status_code == 200
    assert download.content == b"assembled-mp4"

    rights_blocked = client.post(f"/orchestration/runs/{run['id']}/advance")
    assert rights_blocked.status_code == 409
    video_asset = video_assets[0]
    approved = client.patch(f"/assets/{video_asset['id']}/approval", json={
        "decision": "approved", "rights_reviewed": True, "publication_allowed": True
    })
    assert approved.status_code == 200
    advanced = client.post(f"/orchestration/runs/{run['id']}/advance")
    assert advanced.status_code == 200
    assert advanced.json()["stage"] == "video_ready_for_review"


def test_video_submission_requires_explicit_confirmation(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    response = client.post(
        f"/orchestration/runs/{run['id']}/submit-video",
        json={"confirm_external_generation": False}
    )
    assert response.status_code == 409
    assert fake.created == []

def test_start_video_worker_requires_persisted_tasks_and_starts_background_poll(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    submitted = client.post(
        f"/orchestration/runs/{run['id']}/submit-video",
        json={"confirm_external_generation": True}
    )
    assert submitted.status_code == 200

    calls = []
    monkeypatch.setattr(api, "_poll_video_worker",
                        lambda run_id, max_wait, interval: calls.append((str(run_id), max_wait, interval)))
    response = client.post(
        f"/orchestration/runs/{run['id']}/start-video-worker",
        json={"max_wait_seconds": 120, "poll_interval_seconds": 10}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "polling_started"
    assert calls == [(run["id"], 120, 10)]


def test_start_video_worker_rejects_runs_without_submitted_tasks(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    response = client.post(
        f"/orchestration/runs/{run['id']}/start-video-worker",
        json={"max_wait_seconds": 120, "poll_interval_seconds": 10}
    )
    assert response.status_code == 409

def test_narrated_manuscript_workflow_includes_audio_and_subtitles(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    monkeypatch.setenv("MEDIAOS_VIDEO_DIR", str(tmp_path / "narrated-output"))

    submitted = client.post(
        f"/orchestration/runs/{run['id']}/submit-narrated-video",
        json={
            "confirm_external_generation": True,
            "segment_duration_seconds": 8,
            "voice": "en-US-AriaNeural",
        }
    )
    assert submitted.status_code == 200
    assert submitted.json()["workflow"] == "agnes_manuscript_with_tts_and_subtitles"
    assert fake.manuscript[0] == "Have you ever wondered about Himalayan pink salt? A verified product fact. That is one detail worth knowing about Himalayan pink salt. What would you like to learn next?"
    assert fake.manuscript[1] == 8
    assert fake.manuscript[2] == "en-US-AriaNeural"

    polled = client.post(f"/orchestration/runs/{run['id']}/poll-video")
    assert polled.status_code == 200
    result = polled.json()
    assert result["status"] == "completed"
    assert result["audio_included"] is True
    assert result["subtitles_burned_in"] is True
    assert result["stage"] == "video_ready_for_rights_review"
    assert Path(result["final_video_path"]).is_file()

    assets = client.get(f"/assets?job_id={run['job_id']}").json()
    video = next(item for item in assets if item["asset_type"] == "video_file")
    assert video["provenance"]["publication_allowed"] is False
    assert video["approval"] == "pending"

    # Repeated polling after completion must be idempotent.
    repeated = client.post(f"/orchestration/runs/{run['id']}/poll-video")
    assert repeated.status_code == 200
    assert repeated.json()["status"] == "completed"
    assert len([item for item in client.get(f"/assets?job_id={run['job_id']}").json()
                if item["asset_type"] == "video_file"]) == 1


def test_narrated_workflow_requires_explicit_confirmation(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    response = client.post(
        f"/orchestration/runs/{run['id']}/submit-narrated-video",
        json={"confirm_external_generation": False}
    )
    assert response.status_code == 409
    assert not hasattr(fake, "manuscript")


def test_scene_video_uses_only_one_approved_unchanged_audio_asset(tmp_path, monkeypatch):
    import hashlib

    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    monkeypatch.setenv("MEDIAOS_VIDEO_DIR", str(tmp_path / "video-audio-output"))
    monkeypatch.setattr(api, "inspect_video_file", lambda *a, **k: {
        "quality_status": "passed",
        "quality_notes": "Mocked technical QA.",
        "metadata": {"duration_seconds": 25.0, "has_audio": bool(k.get("expected_audio"))},
    })
    submitted = client.post(
        f"/orchestration/runs/{run['id']}/submit-video",
        json={"confirm_external_generation": True},
    )
    assert submitted.status_code == 200

    audio = tmp_path / "approved-mix.wav"
    audio.write_bytes(b"approved narration and music")
    asset = client.post("/assets", json={
        "job_id": run["job_id"],
        "story_draft_id": run["story_draft_id"],
        "asset_type": "audio_file",
        "prompt_or_description": str(audio),
        "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
        "byte_size": audio.stat().st_size,
        "approval": "pending",
        "provenance": {
            "source": "Operator-provided final narration/music mix",
            "licence_basis": "Operator-confirmed rights",
            "publication_allowed": False,
            "training_allowed": False,
            "status": "unreviewed",
        },
    })
    assert asset.status_code == 200
    rights = client.patch(f"/assets/{asset.json()['id']}/approval", json={
        "decision": "approved", "rights_reviewed": True, "publication_allowed": True,
    })
    assert rights.status_code == 200

    captured = {}
    def fake_assemble(clips, output_path, subtitle_path, **kwargs):
        captured["audio_path"] = kwargs.get("audio_path")
        Path(output_path).write_bytes(b"assembled-with-audio")
        return {
            "output_path": str(output_path),
            "clip_count": len(clips),
            "subtitle_burned_in": True,
            "audio_included": kwargs.get("audio_path") is not None,
            "renderer": "test",
            "output_bytes": 21,
        }
    monkeypatch.setattr(api, "assemble_video_clips", fake_assemble)

    polled = client.post(f"/orchestration/runs/{run['id']}/poll-video")
    assert polled.status_code == 200, polled.text
    assert Path(captured["audio_path"]) == audio.resolve()
    assert polled.json()["audio_included"] is True


def test_scene_video_rejects_multiple_approved_audio_assets(tmp_path, monkeypatch):
    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    monkeypatch.setenv("MEDIAOS_VIDEO_DIR", str(tmp_path / "video-multi-audio-output"))
    submitted = client.post(
        f"/orchestration/runs/{run['id']}/submit-video",
        json={"confirm_external_generation": True},
    )
    assert submitted.status_code == 200
    for name in ("mix-a.wav", "mix-b.wav"):
        audio = tmp_path / name
        audio.write_bytes(name.encode())
        client.post("/assets", json={
            "job_id": run["job_id"],
            "story_draft_id": run["story_draft_id"],
            "asset_type": "audio_file",
            "prompt_or_description": str(audio),
            "sha256": __import__("hashlib").sha256(audio.read_bytes()).hexdigest(),
            "byte_size": audio.stat().st_size,
            "approval": "approved",
            "provenance": {
                "source": "Operator-provided audio",
                "licence_basis": "Operator-confirmed rights",
                "publication_allowed": True,
                "training_allowed": False,
                "status": "approved",
            },
        })
    response = client.post(f"/orchestration/runs/{run['id']}/poll-video")
    assert response.status_code == 409
    assert "More than one approved audio asset" in response.json()["detail"]


def test_scene_video_blocks_audio_changed_after_rights_approval(tmp_path, monkeypatch):
    import hashlib

    client, run = make_approved_run(tmp_path, monkeypatch)
    fake = FakeAgnesClient()
    monkeypatch.setattr(api, "AgnesVideoClient", lambda: fake)
    monkeypatch.setenv("MEDIAOS_VIDEO_DIR", str(tmp_path / "video-tampered-audio-output"))
    submitted = client.post(
        f"/orchestration/runs/{run['id']}/submit-video",
        json={"confirm_external_generation": True},
    )
    assert submitted.status_code == 200
    audio = tmp_path / "narration.wav"
    audio.write_bytes(b"original audio")
    asset = client.post("/assets", json={
        "job_id": run["job_id"],
        "story_draft_id": run["story_draft_id"],
        "asset_type": "audio_file",
        "prompt_or_description": str(audio),
        "sha256": hashlib.sha256(audio.read_bytes()).hexdigest(),
        "byte_size": audio.stat().st_size,
        "approval": "pending",
        "provenance": {
            "source": "Operator-provided narration",
            "licence_basis": "Operator-confirmed rights",
            "publication_allowed": False,
            "training_allowed": False,
            "status": "unreviewed",
        },
    })
    assert asset.status_code == 200
    rights = client.patch(f"/assets/{asset.json()['id']}/approval", json={
        "decision": "approved", "rights_reviewed": True, "publication_allowed": True,
    })
    assert rights.status_code == 200
    audio.write_bytes(b"tampered audio")
    response = client.post(f"/orchestration/runs/{run['id']}/poll-video")
    assert response.status_code == 409
    assert "missing or changed since registration" in response.json()["detail"]
