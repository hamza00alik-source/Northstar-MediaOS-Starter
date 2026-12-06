from fastapi.testclient import TestClient

from mediaos.api import app


def test_legacy_local_engine_has_no_browser_dashboard():
    client = TestClient(app)
    assert client.get("/dashboard").status_code == 404
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["mode"] == "local-only"
    assert "dashboard" not in root.json()


def test_model_registry_contains_only_local_model_candidates():
    import json
    from pathlib import Path

    registry_path = Path(__file__).parents[1] / "research" / "model_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    assert registry["policy"]["no_cloud_or_hosted_inference"] is True
    assert registry["policy"]["remote_execution_allowed"] is False
    assert registry["execution_engines"] == []
    ids = {item["id"] for item in registry["models"]}
    assert "agnes" not in ids
    assert "northstar-motion-bootstrap-v1" not in ids
