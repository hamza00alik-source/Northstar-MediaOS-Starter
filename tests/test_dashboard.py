from fastapi.testclient import TestClient
from mediaos.api import app

client = TestClient(app)


def test_dashboard_is_served_as_native_app_notice():
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "Northstar MediaOS" in response.text
    assert "Native Android edition" in response.text
    assert "productForm" not in response.text


def test_root_points_to_dashboard_and_docs():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["dashboard"] == "/dashboard"
