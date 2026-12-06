from fastapi.testclient import TestClient

from mediaos import api
from mediaos.repository import Repository


def test_hosted_generation_routes_are_not_exposed(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "offline.sqlite3"))
    client = TestClient(api.app)
    assert client.post("/providers/agnes/video", json={"prompt": "test"}).status_code == 404
    assert client.post("/jobs/00000000-0000-0000-0000-000000000000/generate-images", json={}).status_code == 404


def test_local_model_asset_still_requires_separate_publication_rights_review(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "approval.sqlite3"))
    client = TestClient(api.app)
    product = client.post("/products", json={"name": "Salt"}).json()
    job = client.post("/jobs", json={
        "product_id": product["id"], "story_title": "Salt story",
    }).json()
    asset = client.post("/assets", json={
        "job_id": job["id"],
        "asset_type": "image_file",
        "prompt_or_description": "/tmp/example.png",
        "approval": "pending",
        "provenance": {
            "source": "Northstar local model runtime",
            "licence_basis": "Model and output rights require review",
            "publication_allowed": False,
            "training_allowed": False,
            "status": "unreviewed",
        },
    }).json()
    blocked = client.patch(f"/assets/{asset['id']}/approval", json={
        "decision": "approved",
        "rights_reviewed": False,
        "publication_allowed": True,
    })
    assert blocked.status_code == 409
    approved = client.patch(f"/assets/{asset['id']}/approval", json={
        "decision": "approved",
        "rights_reviewed": True,
        "publication_allowed": True,
    })
    assert approved.status_code == 200
    assert approved.json()["approval"] == "approved"
    assert approved.json()["provenance"]["status"] == "approved"
