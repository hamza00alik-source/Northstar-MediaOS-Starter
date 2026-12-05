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
