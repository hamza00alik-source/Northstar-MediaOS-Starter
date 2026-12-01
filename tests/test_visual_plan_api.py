from fastapi.testclient import TestClient
from mediaos import api
from mediaos.repository import Repository


def test_visual_plan_api_returns_prompts_without_generating_images(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "visual-plan.sqlite3"))
    client = TestClient(api.app)
    product = client.post("/products", json={
        "name": "Pink salt", "verified_facts": ["Mined in Pakistan"]
    }).json()
    draft = client.post("/story-engine/generate", json={
        "product_id": product["id"], "count": 1
    }).json()[0]
    response = client.post(f"/visual-plans/{draft['id']}", json={})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert len(payload["scenes"]) == len(draft["storyboard"])
    assert payload["generation_status"] == "prompts_only"
    assert client.get("/providers").json()["generation_enabled"] is False


def test_visual_plan_api_rejects_unknown_draft():
    client = TestClient(api.app)
    import uuid
    response = client.post(f"/visual-plans/{uuid.uuid4()}", json={})
    assert response.status_code == 404
