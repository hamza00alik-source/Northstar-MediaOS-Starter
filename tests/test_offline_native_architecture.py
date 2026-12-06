from pathlib import Path

from fastapi.testclient import TestClient

from mediaos.api import app


ROOT = Path(__file__).parents[1]


def test_legacy_local_engine_has_no_browser_dashboard():
    client = TestClient(app)
    assert client.get("/dashboard").status_code == 404
    root = client.get("/")
    assert root.status_code == 200
    assert root.json()["mode"] == "local-only"
    assert "dashboard" not in root.json()


def test_android_manifest_has_no_network_permission():
    manifest = (ROOT / "android" / "app" / "src" / "main" / "AndroidManifest.xml").read_text()
    assert "android.permission.INTERNET" not in manifest
    assert 'usesCleartextTraffic="true"' not in manifest


def test_model_registry_contains_only_local_model_candidates():
    import json

    registry = json.loads((ROOT / "research" / "model_registry.json").read_text(encoding="utf-8"))
    assert registry["policy"]["no_cloud_or_hosted_inference"] is True
    assert registry["policy"]["remote_execution_allowed"] is False
    assert registry["execution_engines"] == []
    ids = {item["id"] for item in registry["models"]}
    assert "agnes" not in ids
    assert "northstar-motion-bootstrap-v1" not in ids
