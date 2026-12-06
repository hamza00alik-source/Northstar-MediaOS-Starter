from pathlib import Path


def test_legacy_dashboard_has_no_hosted_ai_generation_controls():
    html = (Path(__file__).parents[1] / "mediaos" / "static" / "index.html").read_text(encoding="utf-8")
    for forbidden in ("Agnes", "Cloudflare", "/submit-video", "/poll-video", "/providers/agnes"):
        assert forbidden.lower() not in html.lower()


def test_legacy_dashboard_does_not_probe_comfyui_or_remote_execution():
    html = (Path(__file__).parents[1] / "mediaos" / "static" / "index.html").read_text(encoding="utf-8")
    assert "comfyui" not in html.lower()
    assert "/execution/comfyui/status" not in html


def test_model_registry_contains_only_local_model_candidates():
    import json

    registry_path = Path(__file__).parents[1] / "research" / "model_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    assert registry["policy"]["no_cloud_or_hosted_inference"] is True
    assert registry["policy"]["remote_execution_allowed"] is False
    assert registry["execution_engines"] == []
    ids = {item["id"] for item in registry["models"]}
    assert "agnes" not in ids
    assert "northstar-motion-bootstrap-v1" not in ids
