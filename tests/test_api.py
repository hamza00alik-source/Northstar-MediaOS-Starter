from fastapi.testclient import TestClient
from mediaos import api
from mediaos.repository import Repository


def test_campaign_requires_existing_product(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "api.sqlite3"))
    client = TestClient(api.app)
    response = client.post("/campaigns", json={"name": "Test", "product_id": "00000000-0000-0000-0000-000000000001"})
    assert response.status_code == 404


def test_product_and_campaign_api(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "api.sqlite3"))
    client = TestClient(api.app)
    product = client.post("/products", json={"name": "Pink salt"})
    assert product.status_code == 200
    campaign = client.post("/campaigns", json={"name": "Inside Pakistan", "product_id": product.json()["id"]})
    assert campaign.status_code == 200
    assert client.get("/campaigns").json()[0]["name"] == "Inside Pakistan"
