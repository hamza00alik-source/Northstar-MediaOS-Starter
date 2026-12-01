from fastapi.testclient import TestClient
from mediaos.api import app

client = TestClient(app)


def test_dashboard_is_served():
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "MediaOS" in response.text
    assert "productForm" in response.text


def test_root_points_to_dashboard_and_docs():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["dashboard"] == "/dashboard"
