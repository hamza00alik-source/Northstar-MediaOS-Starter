"""Read-only model catalogue and fail-closed eligibility checks."""
import json
from pathlib import Path
from typing import Any

REGISTRY_PATH = Path(__file__).resolve().parent.parent / "research" / "model_registry.json"


class ModelRegistryError(ValueError):
    pass


def load_registry(path: str | Path = REGISTRY_PATH) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelRegistryError(f"Model registry could not be loaded: {exc}") from exc
    if data.get("schema_version") != "1.0" or not isinstance(data.get("models"), list):
        raise ModelRegistryError("Unsupported or invalid model registry schema.")
    ids = [item.get("id") for item in data["models"]]
    if len(ids) != len(set(ids)) or any(not item for item in ids):
        raise ModelRegistryError("Model registry contains missing or duplicate model IDs.")
    return data


def get_model(model_id: str, registry: dict[str, Any] | None = None) -> dict[str, Any] | None:
    data = registry or load_registry()
    return next((item for item in data["models"] if item["id"] == model_id), None)


def assert_model_generation_allowed(
    model: dict[str, Any],
    *,
    confirm: bool,
    territory: str | None = None,
    publication: bool = False,
    training: bool = False,
) -> None:
    """Fail closed; catalogue entries are metadata, not runtime authorization."""
    if not confirm:
        raise ModelRegistryError("Explicit confirmation is required before model execution.")
    if not isinstance(model, dict) or not model.get("enabled") or not model.get("generation_allowed"):
        raise ModelRegistryError("This model is disabled in the Northstar registry.")
    if model.get("review_status") != "approved":
        raise ModelRegistryError("Model license and service terms have not been approved.")
    if model.get("commercial_use") != "approved":
        raise ModelRegistryError("Commercial-use permission has not been approved.")
    territory_rule = str(model.get("territory", "")).lower()
    if territory and not (territory_rule == "worldwide" or territory_rule.startswith("not_restricted")):
        raise ModelRegistryError("Model territory eligibility is unknown or restricted; manual license review is required.")
    if publication and not model.get("publication_allowed"):
        raise ModelRegistryError("Publication rights have not been approved.")
    if training and not model.get("training_allowed"):
        raise ModelRegistryError("Training use is not approved for this model or its outputs.")
