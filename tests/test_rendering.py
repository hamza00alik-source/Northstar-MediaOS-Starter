from pathlib import Path
from PIL import Image

import pytest
from fastapi.testclient import TestClient

from mediaos import api
from mediaos.models import Product, StoryDraft, StoryboardShot
from mediaos.rendering import RenderError, build_srt, render_storyboard
from mediaos.repository import Repository


def sample_draft():
    product = Product(name="Salt", verified_facts=["Mined in Pakistan"])
    return StoryDraft(
        product_id=product.id, title="Salt origin", angle="Origin", source_fact="Mined in Pakistan",
        hook="Where does salt begin?", script="Opening. Fact. Closing.", target_duration_seconds=12,
        storyboard=[
            StoryboardShot(shot_number=1, start_seconds=0, duration_seconds=4, voiceover="Opening.", visual_prompt="Salt closeup"),
            StoryboardShot(shot_number=2, start_seconds=4, duration_seconds=4, voiceover="Mined in Pakistan.", visual_prompt="Mine landscape"),
            StoryboardShot(shot_number=3, start_seconds=8, duration_seconds=4, voiceover="Learn more.", visual_prompt="Product hero"),
        ],
    )


def test_srt_covers_storyboard_timing():
    srt = build_srt(sample_draft())
    assert "00:00:00,000 --> 00:00:04,000" in srt
    assert "00:00:08,000 --> 00:00:12,000" in srt
    assert "Mined in Pakistan." in srt


def test_renderer_rejects_unknown_motion_mode(tmp_path, monkeypatch):
    images = []
    for index in range(3):
        path = tmp_path / f"scene-{index}.png"
        path.write_bytes(b"test-image")
        images.append(str(path))
    monkeypatch.setattr("mediaos.rendering.shutil.which", lambda _: "/usr/bin/ffmpeg")
    with pytest.raises(RenderError, match="motion_mode"):
        render_storyboard(sample_draft(), images, str(tmp_path / "out.mp4"), motion_mode="spin")


def test_renderer_requires_exact_image_count(tmp_path, monkeypatch):
    monkeypatch.setattr("mediaos.rendering.shutil.which", lambda _: "/usr/bin/ffmpeg")
    with pytest.raises(RenderError, match="exactly one"):
        render_storyboard(sample_draft(), ["one.png"], str(tmp_path / "out.mp4"))


def test_renderer_builds_mp4_and_srt_with_ffmpeg(tmp_path, monkeypatch):
    images = []
    for index in range(3):
        path = tmp_path / f"scene-{index}.png"
        path.write_bytes(b"test-image")
        images.append(str(path))
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"test-audio")
    captured = {}

    monkeypatch.setattr("mediaos.rendering.shutil.which", lambda _: "/usr/bin/ffmpeg")
    def fake_run(command, **kwargs):
        captured["command"] = command
        Path(command[-1]).write_bytes(b"mock-mp4")
        return type("Result", (), {"stderr": ""})()
    monkeypatch.setattr("mediaos.rendering.subprocess.run", fake_run)

    result = render_storyboard(sample_draft(), images, str(tmp_path / "render.mp4"), str(audio))
    assert Path(result["output_path"]).read_bytes() == b"mock-mp4"
    assert Path(result["subtitle_path"]).exists()
    assert result["audio_included"] is True
    assert "libx264" in captured["command"]
    assert any("zoompan=" in item for item in captured["command"])
    assert result["motion_mode"] == "ken_burns"
    assert result["quality_checks"]["output_nonempty"]
    assert "concat=n=3:v=1:a=0" in captured["command"][-5] or any("concat=n=3:v=1:a=0" in item for item in captured["command"])


def test_render_api_requires_registered_rights_approved_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "store", Repository(tmp_path / "api.sqlite3"))
    monkeypatch.setenv("MEDIAOS_ASSET_DIR", str(tmp_path))
    monkeypatch.setattr(api, "render_storyboard", lambda draft, paths, output, voice, **kwargs: {
        "output_path": output, "subtitle_path": str(tmp_path / "render.srt"),
        "duration_seconds": draft.target_duration_seconds, "resolution": "1080x1920",
        "audio_included": False, "renderer": "mock"
    })
    client = TestClient(api.app)
    product = client.post("/products", json={"name": "Salt", "verified_facts": ["Mined in Pakistan"]}).json()
    draft = client.post("/story-engine/generate", json={"product_id": product["id"], "count": 1}).json()[0]
    client.patch(f"/story-engine/drafts/{draft['id']}/approval", json={"decision": "approved"})
    job = client.post("/jobs", json={"product_id": product["id"], "story_title": draft["title"]}).json()
    for status in ["queued", "preparing"]:
        assert client.post(f"/jobs/{job['id']}/transition", json={"status": status}).status_code == 200
    scene_paths = []
    for index, shot in enumerate(draft["storyboard"]):
        path = tmp_path / f"scene-{index}.png"
        Image.new("RGB", (512, 512), (120, 100, 80)).save(path, format="PNG")
        scene_paths.append(str(path))
        asset = {
            "job_id": job["id"], "story_draft_id": draft["id"], "asset_type": "image_file",
            "shot_number": shot["shot_number"],
            "prompt_or_description": str(path), "approval": "approved",
            "provenance": {"source": "Original operator-provided image", "licence_basis": "owned", "publication_allowed": True, "training_allowed": False, "status": "approved"}
        }
        registered = client.post("/assets", json=asset)
        assert registered.status_code == 200
        assert client.post(f"/assets/{registered.json()['id']}/quality-check").status_code == 200
    response = client.post(f"/jobs/{job['id']}/render", json={
        "story_draft_id": draft["id"], "image_paths": scene_paths,
        "output_path": str(tmp_path / "final.mp4")
    })
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "ready_for_review"

