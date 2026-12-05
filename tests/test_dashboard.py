from fastapi.testclient import TestClient
from mediaos.api import app

client = TestClient(app)


def test_dashboard_is_served():
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "Northstar" in response.text
    assert "productForm" in response.text
    assert 'rel="manifest"' in response.text
    assert "serviceWorker.register" in response.text


def test_pwa_manifest_is_served():
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/manifest+json")
    assert response.json()["name"] == "Northstar MediaOS"
    assert response.json()["start_url"] == "/dashboard"


def test_service_worker_is_root_scoped_and_does_not_cache_api_data():
    response = client.get("/service-worker.js")
    assert response.status_code == 200
    assert response.headers["service-worker-allowed"] == "/"
    assert "orchestration" in response.text
    assert "Never cache API data" in response.text


def test_root_points_to_dashboard_and_docs():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["dashboard"] == "/dashboard"

import base64


def test_public_mode_fails_closed_without_credentials(monkeypatch):
    monkeypatch.setenv("MEDIAOS_PUBLIC_DEPLOYMENT", "true")
    monkeypatch.delenv("MEDIAOS_AUTH_USERNAME", raising=False)
    monkeypatch.delenv("MEDIAOS_AUTH_PASSWORD", raising=False)
    response = TestClient(app, base_url="https://northstar.example").get("/dashboard")
    assert response.status_code == 503


def test_public_mode_requires_https(monkeypatch):
    monkeypatch.setenv("MEDIAOS_PUBLIC_DEPLOYMENT", "true")
    monkeypatch.setenv("MEDIAOS_AUTH_USERNAME", "operator")
    monkeypatch.setenv("MEDIAOS_AUTH_PASSWORD", "test-only-password")
    response = TestClient(app, base_url="http://northstar.example").get("/dashboard")
    assert response.status_code == 400


def test_public_mode_requires_valid_operator_credentials(monkeypatch):
    monkeypatch.setenv("MEDIAOS_PUBLIC_DEPLOYMENT", "true")
    monkeypatch.setenv("MEDIAOS_AUTH_USERNAME", "operator")
    monkeypatch.setenv("MEDIAOS_AUTH_PASSWORD", "test-only-password")
    client = TestClient(app, base_url="https://northstar.example")
    denied = client.get("/dashboard")
    assert denied.status_code == 401
    assert "WWW-Authenticate" in denied.headers
    token = base64.b64encode(b"operator:test-only-password").decode()
    allowed = client.get("/dashboard", headers={"Authorization": f"Basic {token}"})
    assert allowed.status_code == 200


def test_public_mode_blocks_cross_origin_requests(monkeypatch):
    monkeypatch.setenv("MEDIAOS_PUBLIC_DEPLOYMENT", "true")
    monkeypatch.setenv("MEDIAOS_AUTH_USERNAME", "operator")
    monkeypatch.setenv("MEDIAOS_AUTH_PASSWORD", "test-only-password")
    token = base64.b64encode(b"operator:test-only-password").decode()
    client = TestClient(app, base_url="https://northstar.example")
    response = client.post(
        "/products",
        headers={"Authorization": f"Basic {token}", "Origin": "https://attacker.example"},
        json={"name": "Should be blocked"},
    )
    assert response.status_code == 403
