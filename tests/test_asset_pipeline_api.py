from fastapi.testclient import TestClient

from mediaos import api
from mediaos.repository import Repository


def setup_preparing_job(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "asset-api.sqlite3"))
    client = TestClient(api.app)
    product = client.post("/products", json={
        "name": "Himalayan pink salt",
        "verified_facts": ["Sourced in Pakistan"],
    }).json()
    draft = client.post("/story-engine/generate", json={
        "product_id": product["id"], "count": 1, "duration_seconds": 12,
    }).json()[0]
    assert client.patch(
        f"/story-engine/drafts/{draft['id']}/approval",
        json={"decision": "approved"},
    ).status_code == 200
    job = client.post("/jobs", json={
        "product_id": product["id"], "story_title": draft["title"],
    }).json()
    for status in ["queued", "preparing"]:
        assert client.post(
            f"/jobs/{job['id']}/transition", json={"status": status},
        ).status_code == 200
    return client, product, draft, job


def test_external_image_generation_requires_request_confirmation(tmp_path, monkeypatch):
    client, _, draft, job = setup_preparing_job(tmp_path, monkeypatch)
    response = client.post(f"/jobs/{job['id']}/generate-images", json={
        "story_draft_id": draft["id"],
    })
    assert response.status_code == 409
    assert "Explicit confirmation" in response.text


def test_external_image_generation_remains_blocked_without_provider_approval(tmp_path, monkeypatch):
    for key in [
        "CLOUDFLARE_ACCOUNT_ID",
        "CLOUDFLARE_API_TOKEN",
        "MEDIAOS_CLOUDFLARE_PROVIDER_ENABLED",
        "MEDIAOS_CLOUDFLARE_FREE_PLAN_CONFIRMED",
        "MEDIAOS_CLOUDFLARE_TERMS_APPROVED",
        "MEDIAOS_CLOUDFLARE_USER_APPROVED",
    ]:
        monkeypatch.delenv(key, raising=False)
    client, _, draft, job = setup_preparing_job(tmp_path, monkeypatch)
    response = client.post(f"/jobs/{job['id']}/generate-images", json={
        "story_draft_id": draft["id"],
        "confirm_external_generation": True,
    })
    assert response.status_code == 403
    assert "disabled" in response.text.lower()


def test_generated_asset_needs_rights_review_before_publication_approval(tmp_path, monkeypatch):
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
            "source": "Cloudflare Workers AI hosted inference",
            "licence_basis": "Hosted output terms need review",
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
