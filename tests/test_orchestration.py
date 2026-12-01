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
