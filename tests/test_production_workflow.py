from fastapi.testclient import TestClient
from mediaos import api
from mediaos.repository import Repository


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "production.sqlite3"))
    return TestClient(api.app)


def test_draft_requires_explicit_approval(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    product = client.post("/products", json={"name": "Salt"}).json()
    draft = client.post("/story-engine/generate", json={
        "product_id": product["id"], "count": 1
    }).json()[0] if False else None
    # The story engine intentionally refuses products without verified facts.
    product = client.post("/products", json={"name": "Salt", "verified_facts": ["Mined in Pakistan"]}).json()
    draft = client.post("/story-engine/generate", json={"product_id": product["id"], "count": 1}).json()[0]
    assert draft["status"] == "draft"
    approved = client.patch(f"/story-engine/drafts/{draft['id']}/approval", json={"decision": "approved"})
    assert approved.status_code == 200
    assert approved.json()["status"] == "approved"


def test_job_transitions_are_validated_and_audited(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    product = client.post("/products", json={"name": "Salt"}).json()
    job = client.post("/jobs", json={"product_id": product["id"], "story_title": "Origin"}).json()
    invalid = client.post(f"/jobs/{job['id']}/transition", json={"status": "completed"})
    assert invalid.status_code == 409
    for status in ["queued", "preparing", "ready_for_review", "approved", "completed"]:
        response = client.post(f"/jobs/{job['id']}/transition", json={"status": status})
        assert response.status_code == 200
    events = client.get(f"/jobs/{job['id']}/events").json()
    assert [event["to_status"] for event in events] == ["queued", "preparing", "ready_for_review", "approved", "completed"]


def test_unapproved_asset_blocks_review_transition(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    product = client.post("/products", json={"name": "Salt"}).json()
    job = client.post("/jobs", json={"product_id": product["id"], "story_title": "Origin"}).json()
    for status in ["queued", "preparing"]:
        client.post(f"/jobs/{job['id']}/transition", json={"status": status})
    asset = {
        "job_id": job["id"], "asset_type": "visual_prompt",
        "prompt_or_description": "Original salt crystals visual",
        "provenance": {"source": "Northstar authored prompt", "licence_basis": "original", "publication_allowed": True, "training_allowed": False, "status": "approved"},
        "approval": "pending"
    }
    created = client.post("/assets", json=asset)
    assert created.status_code == 200
    blocked = client.post(f"/jobs/{job['id']}/transition", json={"status": "ready_for_review"})
    assert blocked.status_code == 409
    asset["approval"] = "approved"
    asset["id"] = created.json()["id"]
    assert client.post("/assets", json=asset).status_code == 200
    allowed = client.post(f"/jobs/{job['id']}/transition", json={"status": "ready_for_review"})
    assert allowed.status_code == 200
