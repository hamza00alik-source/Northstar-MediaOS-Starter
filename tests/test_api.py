from fastapi.testclient import TestClient
from mediaos import api
from mediaos.repository import Repository


def isolated_client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "api.sqlite3"))
    return TestClient(api.app)


def test_campaign_requires_existing_product(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    response = client.post("/campaigns", json={"name": "Test", "product_id": "00000000-0000-0000-0000-000000000001"})
    assert response.status_code == 404


def test_product_and_campaign_api(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    product = client.post("/products", json={"name": "Pink salt"})
    assert product.status_code == 200
    campaign = client.post("/campaigns", json={"name": "Inside Pakistan", "product_id": product.json()["id"]})
    assert campaign.status_code == 200
    assert client.get("/campaigns").json()[0]["name"] == "Inside Pakistan"


def test_story_engine_endpoint_persists_drafts(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    product = client.post("/products", json={
        "name": "Himalayan pink salt",
        "verified_facts": ["The product is mined in Pakistan."]
    }).json()
    response = client.post("/story-engine/generate", json={
        "product_id": product["id"], "count": 2, "duration_seconds": 25
    })
    assert response.status_code == 200
    assert len(response.json()) == 2
    assert client.get("/story-engine/drafts").json() == response.json()


def test_story_engine_requires_verified_facts(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    product = client.post("/products", json={"name": "Unverified item"}).json()
    response = client.post("/story-engine/generate", json={"product_id": product["id"]})
    assert response.status_code == 422
