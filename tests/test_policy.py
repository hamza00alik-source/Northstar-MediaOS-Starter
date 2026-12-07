from fastapi.testclient import TestClient

from mediaos import api
from mediaos.repository import Repository


def test_provider_catalog_is_empty_in_offline_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "offline.sqlite3"))
    response = TestClient(api.app).get("/providers")
    assert response.status_code == 200
    assert response.json()["providers"] == []
    assert response.json()["generation_enabled"] is False


def test_provider_check_route_is_not_exposed(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "offline.sqlite3"))
    response = TestClient(api.app).post("/providers/remote/check", json={})
    assert response.status_code == 404
