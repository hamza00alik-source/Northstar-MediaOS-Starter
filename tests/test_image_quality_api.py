from PIL import Image
from uuid import UUID
from fastapi.testclient import TestClient

from mediaos import api
from mediaos.repository import Repository


def test_quality_check_persists_decoded_image_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "qa.sqlite3"))
    monkeypatch.setenv("MEDIAOS_ASSET_DIR", str(tmp_path))
    client = TestClient(api.app)
    product = client.post("/products", json={"name": "Salt"}).json()
    job = client.post("/jobs", json={"product_id": product["id"], "story_title": "Salt"}).json()
    path = tmp_path / "scene.png"
    Image.new("RGB", (640, 512), (70, 90, 110)).save(path, format="PNG")
    asset = client.post("/assets", json={
        "job_id": job["id"], "asset_type": "image_file",
        "shot_number": 1, "prompt_or_description": str(path),
        "provenance": {"source": "test fixture", "licence_basis": "test"}
    }).json()

    response = client.post(f"/assets/{asset['id']}/quality-check")
    assert response.status_code == 200
    assert response.json()["quality_status"] == "passed"
    assert response.json()["image_width"] == 640
    assert response.json()["image_height"] == 512
    assert len(response.json()["sha256"]) == 64
    Image.new("RGB", (640, 512), (1, 2, 3)).save(path, format="PNG")
    saved = api.store.get("assets", UUID(asset["id"]))
    assert api._asset_integrity_matches(saved) is False


def test_quality_check_rejects_corrupt_file_and_external_path(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "qa-fail.sqlite3"))
    root = tmp_path / "assets"
    root.mkdir()
    monkeypatch.setenv("MEDIAOS_ASSET_DIR", str(root))
    client = TestClient(api.app)
    product = client.post("/products", json={"name": "Salt"}).json()
    job = client.post("/jobs", json={"product_id": product["id"], "story_title": "Salt"}).json()

    bad_path = root / "bad.png"
    bad_path.write_bytes(b"broken image")
    bad = client.post("/assets", json={
        "job_id": job["id"], "asset_type": "image_file",
        "shot_number": 1, "prompt_or_description": str(bad_path),
        "provenance": {"source": "test fixture", "licence_basis": "test"}
    }).json()
    failed = client.post(f"/assets/{bad['id']}/quality-check")
    assert failed.status_code == 422
    assert client.get("/assets").json()[0]["quality_status"] == "failed"

    outside = tmp_path / "outside.png"
    Image.new("RGB", (512, 512)).save(outside, format="PNG")
    external = client.post("/assets", json={
        "job_id": job["id"], "asset_type": "image_file",
        "shot_number": 2, "prompt_or_description": str(outside),
        "provenance": {"source": "test fixture", "licence_basis": "test"}
    }).json()
    denied = client.post(f"/assets/{external['id']}/quality-check")
    assert denied.status_code == 403
