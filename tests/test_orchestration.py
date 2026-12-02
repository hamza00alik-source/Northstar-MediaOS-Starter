from io import BytesIO
from pathlib import Path

from PIL import Image
from fastapi.testclient import TestClient
from mediaos import api
from mediaos.repository import Repository


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "orchestration.sqlite3"))
    return TestClient(api.app)


def test_run_creates_local_plan_and_waits_for_story_approval(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    product = client.post("/products", json={
        "name": "Himalayan pink salt",
        "verified_facts": ["A verified product fact."]
    }).json()
    response = client.post("/orchestration/runs", json={"product_id": product["id"]})
    assert response.status_code == 200
    run = response.json()
    assert run["stage"] == "story_approval_required"
    assert len(run["visual_plan"]["scenes"]) == 3
    assert client.get("/orchestration/runs").json()[0]["id"] == run["id"]
    blocked = client.post(f"/orchestration/runs/{run['id']}/advance")
    assert blocked.status_code == 409


def test_run_advances_only_after_story_approval_and_scene_rights(tmp_path, monkeypatch):
    asset_root = tmp_path / "assets"
    asset_root.mkdir()
    monkeypatch.setenv("MEDIAOS_ASSET_DIR", str(asset_root))
    client = client_for(tmp_path, monkeypatch)
    product = client.post("/products", json={
        "name": "Salt", "verified_facts": ["One verified fact."]
    }).json()
    run = client.post("/orchestration/runs", json={"product_id": product["id"]}).json()
    approved_draft = client.patch(
        f"/story-engine/drafts/{run['story_draft_id']}/approval",
        json={"decision": "approved"}
    )
    assert approved_draft.status_code == 200

    run = client.post(f"/orchestration/runs/{run['id']}/advance").json()
    assert run["stage"] == "visual_assets_required"

    for shot in approved_draft.json()["storyboard"]:
        image_path = asset_root / f"scene-{shot['shot_number']}.png"
        image = Image.new("RGB", (512, 512), (100, 120, 140))
        image.save(image_path, format="PNG")
        asset = client.post("/assets", json={
            "job_id": run["job_id"],
            "story_draft_id": run["story_draft_id"],
            "asset_type": "image_file",
            "shot_number": shot["shot_number"],
            "prompt_or_description": str(image_path),
            "provenance": {
                "source": "test fixture",
                "licence_basis": "test permission",
                "publication_allowed": True,
                "training_allowed": False,
                "status": "unreviewed"
            },
            "approval": "pending"
        })
        assert asset.status_code == 200
        checked = client.post(f"/assets/{asset.json()['id']}/quality-check")
        assert checked.status_code == 200
        assert checked.json()["quality_status"] == "passed"

    blocked = client.post(f"/orchestration/runs/{run['id']}/advance")
    assert blocked.status_code == 409

    assets = client.get(f"/assets?job_id={run['job_id']}").json()
    for asset in assets:
        approved = client.patch(f"/assets/{asset['id']}/approval", json={
            "decision": "approved", "rights_reviewed": True,
            "publication_allowed": True
        })
        assert approved.status_code == 200

    ready = client.post(f"/orchestration/runs/{run['id']}/advance")
    assert ready.status_code == 200
    assert ready.json()["stage"] == "ready_to_render"


def test_orchestration_does_not_trigger_external_generation(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    product = client.post("/products", json={
        "name": "Salt", "verified_facts": ["One verified fact."]
    }).json()
    run = client.post("/orchestration/runs", json={"product_id": product["id"]})
    assert run.status_code == 200
    assert client.get("/providers").json()["generation_enabled"] is False


def _prepare_renderable_run(client, tmp_path):
    asset_root = tmp_path / "approved-assets"
    asset_root.mkdir()
    product = client.post("/products", json={
        "name": "Salt", "verified_facts": ["One verified fact."]
    }).json()
    run = client.post("/orchestration/runs", json={"product_id": product["id"]}).json()
    draft = client.patch(
        f"/story-engine/drafts/{run['story_draft_id']}/approval",
        json={"decision": "approved"},
    ).json()
    run = client.post(f"/orchestration/runs/{run['id']}/advance").json()
    for shot in draft["storyboard"]:
        path = asset_root / f"shot-{shot['shot_number']}.png"
        Image.new("RGB", (512, 512), (80, 100, 120)).save(path, format="PNG")
        created = client.post("/assets", json={
            "job_id": run["job_id"], "story_draft_id": run["story_draft_id"],
            "asset_type": "image_file", "shot_number": shot["shot_number"],
            "prompt_or_description": str(path),
            "provenance": {
                "source": "test owned asset", "licence_basis": "test fixture",
                "publication_allowed": True, "training_allowed": False,
                "status": "unreviewed",
            },
        }).json()
        assert client.post(f"/assets/{created['id']}/quality-check").status_code == 200
        approved = client.patch(f"/assets/{created['id']}/approval", json={
            "decision": "approved", "rights_reviewed": True,
            "publication_allowed": True,
        })
        assert approved.status_code == 200
    ready = client.post(f"/orchestration/runs/{run['id']}/advance")
    assert ready.status_code == 200
    assert ready.json()["stage"] == "ready_to_render"
    return ready.json()


def test_local_render_is_queued_idempotently_and_requires_all_gates(tmp_path, monkeypatch):
    from mediaos import production_worker
    from mediaos.repository import Repository

    monkeypatch.setenv("MEDIAOS_ASSET_DIR", str(tmp_path / "assets"))
    monkeypatch.setenv("MEDIAOS_OUTPUT_DIR", str(tmp_path / "outputs"))
    monkeypatch.setattr(api, "store", Repository(tmp_path / "queue-render.sqlite3"))
    client = TestClient(api.app)
    product = client.post("/products", json={
        "name": "Salt", "verified_facts": ["One verified fact."]
    }).json()
    run = client.post("/orchestration/runs", json={"product_id": product["id"]}).json()
    blocked = client.post(f"/orchestration/runs/{run['id']}/enqueue-render")
    assert blocked.status_code == 409

    # Use the existing approval flow to make the run eligible.
    draft = client.patch(
        f"/story-engine/drafts/{run['story_draft_id']}/approval",
        json={"decision": "approved"},
    ).json()
    run = client.post(f"/orchestration/runs/{run['id']}/advance").json()
    asset_root = tmp_path / "assets"
    asset_root.mkdir()
    for shot in draft["storyboard"]:
        path = asset_root / f"scene-{shot['shot_number']}.png"
        Image.new("RGB", (512, 512), (80, 100, 120)).save(path, format="PNG")
        asset = client.post("/assets", json={
            "job_id": run["job_id"], "story_draft_id": run["story_draft_id"],
            "asset_type": "image_file", "shot_number": shot["shot_number"],
            "prompt_or_description": str(path),
            "provenance": {
                "source": "owned test fixture", "licence_basis": "test",
                "publication_allowed": True, "training_allowed": False,
                "status": "unreviewed",
            },
        }).json()
        assert client.post(f"/assets/{asset['id']}/quality-check").status_code == 200
        assert client.patch(f"/assets/{asset['id']}/approval", json={
            "decision": "approved", "rights_reviewed": True,
            "publication_allowed": True,
        }).status_code == 200
    ready = client.post(f"/orchestration/runs/{run['id']}/advance").json()
    first = client.post(f"/orchestration/runs/{run['id']}/enqueue-render")
    second = client.post(f"/orchestration/runs/{run['id']}/enqueue-render")
    assert first.status_code == second.status_code == 200
    assert first.json()["task"]["id"] == second.json()["task"]["id"]
    assert first.json()["run"]["stage"] == "render_queued"

    def fake_render(draft_arg, image_paths, output_path, **kwargs):
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        Path(output_path).write_bytes(b"mock-mp4-content")
        subtitle = str(Path(output_path).with_suffix(".srt"))
        Path(subtitle).write_text("1\\n00:00:00,000 --> 00:00:01,000\\nTest\\n")
        return {"output_path": output_path, "subtitle_path": subtitle}
    monkeypatch.setattr(production_worker, "render_storyboard", fake_render)
    monkeypatch.setattr(production_worker, "inspect_video_file", lambda *a, **k: {
        "quality_status": "passed", "quality_notes": "mock FFprobe pass",
        "metadata": {"file_size_bytes": 16, "duration_seconds": 25, "has_audio": False},
    })
    executed = client.post("/work/run-once")
    assert executed.status_code == 200
    assert executed.json()["task"]["status"] == "succeeded"
    final_run = client.get(f"/orchestration/runs/{run['id']}").json()
    assert final_run["stage"] == "video_ready_for_rights_review"
    video_assets = [a for a in client.get("/assets").json() if a["asset_type"] == "video_file"]
    assert len(video_assets) == 1
    assert video_assets[0]["approval"] == "pending"
    assert video_assets[0]["provenance"]["publication_allowed"] is False
    assert client.post(f"/orchestration/runs/{run['id']}/advance").status_code == 409


def test_local_render_worker_rechecks_rights_at_execution_time(tmp_path, monkeypatch):
    from mediaos import production_worker
    from mediaos.repository import Repository

    monkeypatch.setenv("MEDIAOS_ASSET_DIR", str(tmp_path / "assets"))
    monkeypatch.setenv("MEDIAOS_OUTPUT_DIR", str(tmp_path / "outputs"))
    repository = Repository(tmp_path / "rights-recheck.sqlite3")
    monkeypatch.setattr(api, "store", repository)
    client = TestClient(api.app)
    product = client.post("/products", json={
        "name": "Salt", "verified_facts": ["One verified fact."]
    }).json()
    run = client.post("/orchestration/runs", json={"product_id": product["id"]}).json()
    draft = client.patch(
        f"/story-engine/drafts/{run['story_draft_id']}/approval",
        json={"decision": "approved"},
    ).json()
    run = client.post(f"/orchestration/runs/{run['id']}/advance").json()
    asset_root = tmp_path / "assets"
    asset_root.mkdir()
    asset_ids = []
    for shot in draft["storyboard"]:
        path = asset_root / f"img-{shot['shot_number']}.png"
        Image.new("RGB", (512, 512), (80, 100, 120)).save(path, format="PNG")
        asset = client.post("/assets", json={
            "job_id": run["job_id"], "story_draft_id": run["story_draft_id"],
            "asset_type": "image_file", "shot_number": shot["shot_number"],
            "prompt_or_description": str(path),
            "provenance": {"source": "owned", "licence_basis": "test",
                           "publication_allowed": True, "training_allowed": False,
                           "status": "unreviewed"},
        }).json()
        client.post(f"/assets/{asset['id']}/quality-check")
        client.patch(f"/assets/{asset['id']}/approval", json={
            "decision": "approved", "rights_reviewed": True, "publication_allowed": True,
        })
        asset_ids.append(asset["id"])
    run = client.post(f"/orchestration/runs/{run['id']}/advance").json()
    queued = client.post(f"/orchestration/runs/{run['id']}/enqueue-render")
    assert queued.status_code == 200
    revoked = repository.get("assets", __import__("uuid").UUID(asset_ids[0]))
    revoked.approval = "pending"
    revoked.provenance.status = "unreviewed"
    revoked.provenance.publication_allowed = False
    repository.save("assets", revoked)
    monkeypatch.setattr(production_worker, "render_storyboard",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not render")))
    result = client.post("/work/run-once")
    assert result.status_code == 200
    assert result.json()["task"]["status"] == "queued"
    assert "rights approval" in result.json()["task"]["last_error"]
