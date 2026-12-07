import json
import pytest

from mediaos.model_registry import (
    ModelRegistryError,
    assert_model_generation_allowed,
    get_model,
    load_registry,
)


def test_registry_keeps_unverified_generators_disabled():
    registry = load_registry()
    assert registry["schema_version"] == "1.0"
    assert len(registry["models"]) >= 8
    enabled = [model for model in registry["models"] if model["enabled"]]
    assert enabled == []
    assert all(not item["generation_allowed"] for item in registry["models"])
    assert get_model("agnes-video-2-5-flash") is None
    assert get_model("qwen3-5-0-8b")["enabled"] is False
    assert get_model("dreamlite-0-39b")["generation_allowed"] is False
    mobile_i2v = get_model("mobilei2v-0-27b")
    assert mobile_i2v["enabled"] is False
    assert mobile_i2v["generation_allowed"] is False
    assert mobile_i2v["weights_license"] == "not_verified"
    assert mobile_i2v["repository"] == "https://github.com/hustvl/MobileI2V"
    assert "third_party_port_rejected" in mobile_i2v["review_status"]


def test_registry_rejects_duplicate_ids(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text(json.dumps({"schema_version": "1.0", "models": [{"id": "x"}, {"id": "x"}]}))
    with pytest.raises(ModelRegistryError, match="duplicate"):
        load_registry(path)


def test_model_lookup_returns_none_for_unknown_model():
    assert get_model("not-a-real-model") is None


def test_other_disabled_model_cannot_run_even_with_confirmation():
    model = get_model("wan2-1-vace-1-3b")
    with pytest.raises(ModelRegistryError, match="disabled"):
        assert_model_generation_allowed(model, confirm=True)


def test_missing_confirmation_blocks_even_if_model_is_approved():
    model = {
        "enabled": True, "generation_allowed": True, "review_status": "approved",
        "commercial_use": "approved", "publication_allowed": True, "training_allowed": True,
        "territory": "worldwide"
    }
    with pytest.raises(ModelRegistryError, match="Explicit confirmation"):
        assert_model_generation_allowed(model, confirm=False)
