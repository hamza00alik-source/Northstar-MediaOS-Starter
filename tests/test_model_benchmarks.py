from fastapi.testclient import TestClient
from mediaos import api
from mediaos.repository import Repository


def isolated_client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "benchmarks.sqlite3"))
    return TestClient(api.app)


def test_model_catalog_endpoint_is_read_only_and_fail_closed(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    response = client.get("/models")
    assert response.status_code == 200
    assert response.json()["models"]
    assert all(item["enabled"] is False for item in response.json()["models"])


def test_unknown_model_benchmark_rejected(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    response = client.post("/benchmarks", json={"model_id": "missing-model"})
    assert response.status_code == 404


def test_benchmark_can_be_created_without_triggering_inference(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    response = client.post("/benchmarks", json={
        "model_id": "wan2-1-vace-1-3b",
        "prompt": "Create a realistic short story about Himalayan pink salt from Pakistan."
    })
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "planned"
    assert data["output_sha256"] is None
    assert data["publication_allowed"] is False
    assert data["training_allowed"] is False
    assert client.get("/benchmarks").json()[0]["id"] == data["id"]


def test_benchmark_score_validation_and_persistence(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    created = client.post("/benchmarks", json={"model_id": "wan2-1-vace-1-3b"}).json()
    score = client.post(f"/benchmarks/{created['id']}/score", json={
        "output_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "scores": {
            "product_truth": 5, "prompt_adherence": 4, "motion_quality": 3,
            "continuity": 3, "artifacts": 4, "audio": 1,
            "duration_orientation": 4, "runtime_repeatability": 3, "license_clarity": 5
        },
        "reviewer_notes": "Desk-scored test fixture; no actual model output."
    })
    assert score.status_code == 200
    assert score.json()["scores"]["product_truth"] == 5
    assert score.json()["weighted_score"] is not None
    assert score.json()["quality_screen"] == "pass_pending_human_review"
    assert score.json()["output_evidence_verified"] is False
    assert client.get("/benchmarks").json()[0]["reviewer_notes"].startswith("Desk-scored")


def test_comfyui_status_endpoint_is_disabled_without_environment_approval(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    response = client.get("/execution/comfyui/status")
    assert response.status_code == 200
    assert response.json()["connected"] is False
    assert response.json()["execution_enabled"] is False
    assert response.json()["workflow_submission_enabled"] is False
    assert response.json()["blocked"] is True



def test_low_product_truth_or_license_score_fails_quality_screen(tmp_path, monkeypatch):
    client = isolated_client(tmp_path, monkeypatch)
    created = client.post("/benchmarks", json={"model_id": "wan2-1-vace-1-3b"}).json()
    scores = {
        "product_truth": 2, "prompt_adherence": 4, "motion_quality": 4,
        "continuity": 4, "artifacts": 4, "audio": 4,
        "duration_orientation": 4, "runtime_repeatability": 4, "license_clarity": 2
    }
    response = client.post(f"/benchmarks/{created['id']}/score", json={
        "output_sha256": "b" * 64, "scores": scores
    })
    assert response.status_code == 200
    assert response.json()["quality_screen"] == "review_required"
    assert response.json()["publication_allowed"] is False
    assert response.json()["training_allowed"] is False
