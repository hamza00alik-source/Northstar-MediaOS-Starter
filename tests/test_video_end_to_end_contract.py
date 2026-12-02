"""End-to-end local contract test for MediaOS -> Agnes HTTP adapter.

This runs a loopback-only Agnes-compatible test server. It does not contact
Agnes' hosted service, generate AI media, or make any paid/external request.
"""
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fastapi.testclient import TestClient

from mediaos import api
from mediaos.repository import Repository


# Minimal MP4-shaped payload: enough to test transport, persistence and hashing.
# It is deliberately not a decodable video and must never be treated as media QA.
FAKE_MP4 = bytes([0, 0, 0, 24]) + b"ftypisom" + b"northstar-contract-test"


class AgnesContractHandler(BaseHTTPRequestHandler):
    submissions = []

    def log_message(self, format, *args):
        return

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        self.__class__.submissions.append((self.path, body, self.headers.get("Content-Type", "")))
        if self.path != "/api/tasks/manuscript":
            self.send_error(404)
            return
        response = json.dumps({"task_id": "northstar-contract-task"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def do_GET(self):
        if self.path == "/api/tasks/northstar-contract-task":
            response = json.dumps({"status": "completed"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)
            return
        if self.path == "/api/video/northstar-contract-task":
            self.send_response(200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(len(FAKE_MP4)))
            self.end_headers()
            self.wfile.write(FAKE_MP4)
            return
        self.send_error(404)


def test_real_agnes_http_adapter_completes_local_narrated_workflow(tmp_path, monkeypatch):
    AgnesContractHandler.submissions = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), AgnesContractHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        host, port = server.server_address
        monkeypatch.setattr(api, "store", Repository(tmp_path / "http-e2e.sqlite3"))
        monkeypatch.setattr(api, "inspect_video_file", lambda *a, **k: {
            "quality_status": "unavailable",
            "quality_notes": "FFprobe unavailable in contract fixture.",
            "metadata": {},
        })
        monkeypatch.setenv("MEDIAOS_AGNES_BASE_URL", f"http://{host}:{port}")
        monkeypatch.setenv("MEDIAOS_AGNES_ENABLED", "true")
        monkeypatch.setenv("MEDIAOS_AGNES_TERMS_REVIEWED", "true")
        monkeypatch.setenv("MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED", "true")
        monkeypatch.setenv("MEDIAOS_AGNES_USER_APPROVED", "true")
        monkeypatch.setenv("MEDIAOS_AGNES_TTS_ENABLED", "true")
        monkeypatch.setenv("MEDIAOS_AGNES_TTS_TERMS_REVIEWED", "true")
        monkeypatch.setenv("MEDIAOS_AGNES_TTS_COMMERCIAL_USE_ALLOWED", "true")
        monkeypatch.setenv("MEDIAOS_VIDEO_DIR", str(tmp_path / "videos"))

        client = TestClient(api.app)
        product = client.post("/products", json={
            "name": "Himalayan pink salt",
            "verified_facts": ["A verified product fact."],
        })
        assert product.status_code == 200
        run = client.post("/orchestration/runs", json={
            "product_id": product.json()["id"], "duration_seconds": 25,
        })
        assert run.status_code == 200
        run_data = run.json()

        approval = client.patch(
            f"/story-engine/drafts/{run_data['story_draft_id']}/approval",
            json={"decision": "approved"},
        )
        assert approval.status_code == 200
        advanced = client.post(f"/orchestration/runs/{run_data['id']}/advance")
        assert advanced.status_code == 200

        submitted = client.post(
            f"/orchestration/runs/{run_data['id']}/submit-narrated-video",
            json={
                "confirm_external_generation": True,
                "segment_duration_seconds": 8,
                "voice": "en-US-AriaNeural",
            },
        )
        assert submitted.status_code == 200
        assert submitted.json()["provider_task_id"] == "northstar-contract-task"
        assert len(AgnesContractHandler.submissions) == 1
        path, body, content_type = AgnesContractHandler.submissions[0]
        assert path == "/api/tasks/manuscript"
        assert content_type.startswith("multipart/form-data; boundary=")
        assert b"manuscript_text" in body
        assert b"A verified product fact." in body
        assert b"audio_enabled" in body and b"true" in body
        assert b"subtitle_enabled" in body and b"true" in body

        polled = client.post(f"/orchestration/runs/{run_data['id']}/poll-video")
        assert polled.status_code == 200
        result = polled.json()
        assert result["status"] == "completed", result["blocker"]
        assert result["stage"] == "video_ready_for_rights_review"
        assert result["audio_included"] is True
        assert result["subtitles_burned_in"] is True

        video_path = Path(result["final_video_path"])
        assert video_path.is_file()
        assert video_path.read_bytes() == FAKE_MP4
        assets = client.get(f"/assets?job_id={run_data['job_id']}").json()
        video_assets = [item for item in assets if item["asset_type"] == "video_file"]
        assert len(video_assets) == 1
        asset = video_assets[0]
        assert asset["sha256"] == hashlib.sha256(FAKE_MP4).hexdigest()
        assert asset["video_metadata"] == {}
        assert asset["approval"] == "pending"
        assert asset["provenance"]["publication_allowed"] is False
        assert asset["provenance"]["training_allowed"] is False
        assert asset["quality_status"] == "unavailable"
        assert asset["video_metadata"] == {}

        # Technical QA must pass before a human rights decision can be recorded.
        qa_blocked = client.patch(f"/assets/{asset['id']}/approval", json={
            "decision": "approved", "rights_reviewed": True, "publication_allowed": True
        })
        assert qa_blocked.status_code == 409
        assert "FFprobe technical QA" in qa_blocked.json()["detail"]

        # The workflow cannot advance until a separate human rights approval.
        blocked = client.post(f"/orchestration/runs/{run_data['id']}/advance")
        assert blocked.status_code == 409

        # Re-polling must not download/register a duplicate asset.
        repeated = client.post(f"/orchestration/runs/{run_data['id']}/poll-video")
        assert repeated.status_code == 200
        assets_after = client.get(f"/assets?job_id={run_data['job_id']}").json()
        assert len([item for item in assets_after if item["asset_type"] == "video_file"]) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
