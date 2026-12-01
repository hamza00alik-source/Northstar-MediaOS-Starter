import json
import pytest

from mediaos.model_registry import (
    ModelRegistryError,
    assert_model_generation_allowed,
    get_model,
    load_registry,
)


def test_registry_loads_and_all_candidates_are_disabled():
    registry = load_registry()
    assert registry["schema_version"] == "1.0"
    assert len(registry["models"]) >= 8
    assert all(not model["enabled"] for model in registry["models"])
    assert all(not model["generation_allowed"] for model in registry["models"])


def test_registry_rejects_duplicate_ids(tmp_path):
    path = tmp_path / "registry.json"
    path.write_text(json.dumps({"schema_version": "1.0", "models": [{"id": "x"}, {"id": "x"}]}))
    with pytest.raises(ModelRegistryError, match="duplicate"):
        load_registry(path)


def test_model_lookup_returns_none_for_unknown_model():
    assert get_model("not-a-real-model") is None


def test_disabled_model_cannot_run_even_with_confirmation():
    model = get_model("cogvideox-2b")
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


def test_hunyuan_outputs_cannot_be_used_for_training():
    model = get_model("hunyuanvideo-1-5")
    assert model["training_allowed"] is False
    assert "prohibited" in model["output_training"]
