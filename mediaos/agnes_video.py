"""Fail-closed client for a locally running Agnes Video Generator service.

MediaOS talks only to a loopback Agnes service. Agnes itself owns its API key and
upstream requests. This adapter never enables itself from credentials alone.
"""
from __future__ import annotations

import json
import os
import socket
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class AgnesBlocked(RuntimeError):
    pass


class AgnesServiceError(RuntimeError):
    pass


@dataclass(frozen=True)
class AgnesConfig:
    base_url: str = "http://127.0.0.1:8765"
    enabled: bool = False
    terms_reviewed: bool = False
    commercial_use_allowed: bool = False
    user_approved: bool = False
    tts_enabled: bool = False
    tts_terms_reviewed: bool = False
    tts_commercial_use_allowed: bool = False
    timeout_seconds: int = 30

    @classmethod
    def from_env(cls) -> "AgnesConfig":
        return cls(
            base_url=os.getenv("MEDIAOS_AGNES_BASE_URL", "http://127.0.0.1:8765").rstrip("/"),
            enabled=os.getenv("MEDIAOS_AGNES_ENABLED", "").lower() == "true",
            terms_reviewed=os.getenv("MEDIAOS_AGNES_TERMS_REVIEWED", "").lower() == "true",
            commercial_use_allowed=os.getenv("MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED", "").lower() == "true",
            user_approved=os.getenv("MEDIAOS_AGNES_USER_APPROVED", "").lower() == "true",
            tts_enabled=os.getenv("MEDIAOS_AGNES_TTS_ENABLED", "").lower() == "true",
            tts_terms_reviewed=os.getenv("MEDIAOS_AGNES_TTS_TERMS_REVIEWED", "").lower() == "true",
            tts_commercial_use_allowed=os.getenv("MEDIAOS_AGNES_TTS_COMMERCIAL_USE_ALLOWED", "").lower() == "true",
        )

    def assert_allowed(self) -> None:
        parsed = urlparse(self.base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise AgnesBlocked("Agnes adapter may connect only to a local loopback service.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise AgnesBlocked("Agnes service URL contains unsupported credentials or URL components.")
        if not self.enabled:
            raise AgnesBlocked("Agnes video generation is disabled.")
        if not self.terms_reviewed:
            raise AgnesBlocked("Agnes upstream model/service terms have not been reviewed.")
        if not self.commercial_use_allowed:
            raise AgnesBlocked("Commercial-use permission has not been confirmed.")
        if not self.user_approved:
            raise AgnesBlocked("Explicit user approval for external video generation is missing.")


class AgnesVideoClient:
    """Small synchronous adapter for Agnes' documented local HTTP API."""

    provider_id = "agnes-local-service"

    def __init__(self, config: AgnesConfig | None = None, opener=None):
        self.config = config or AgnesConfig.from_env()
        self._opener = opener or urlopen

    def _request(self, path: str, method: str = "GET", data: bytes | None = None,
                 content_type: str | None = None):
        self.config.assert_allowed()
        if not path.startswith("/") or ".." in path:
            raise ValueError("Invalid Agnes API path.")
        headers = {"Accept": "application/json"}
        if content_type:
            headers["Content-Type"] = content_type
        request = Request(self.config.base_url + path, data=data, headers=headers, method=method)
        try:
            with self._opener(request, timeout=self.config.timeout_seconds) as response:
                return response.read()
        except HTTPError as exc:
            raise AgnesServiceError(f"Agnes local service returned HTTP {exc.code}.") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise AgnesServiceError(f"Agnes local service is unavailable ({type(exc).__name__}).") from None

    def assert_tts_allowed(self) -> None:
        self.config.assert_allowed()
        if not self.config.tts_enabled:
            raise AgnesBlocked("Agnes TTS is disabled.")
        if not self.config.tts_terms_reviewed:
            raise AgnesBlocked("Agnes TTS service terms have not been reviewed.")
        if not self.config.tts_commercial_use_allowed:
            raise AgnesBlocked("Commercial-use permission for Agnes TTS has not been confirmed.")

    @staticmethod
    def _multipart(fields: dict[str, str]) -> tuple[bytes, str]:
        boundary = "----MediaOSAgnesBoundary"
        chunks = []
        for name, value in fields.items():
            chunks.extend([
                f"--{boundary}\r\n".encode(),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode(),
                value.encode("utf-8"),
                b"\r\n",
            ])
        chunks.append(f"--{boundary}--\r\n".encode())
        return b"".join(chunks), f"multipart/form-data; boundary={boundary}"

    def create_text_to_video(self, prompt: str, duration_seconds: int = 5) -> str:
        if not prompt.strip():
            raise ValueError("Video prompt must not be empty.")
        if duration_seconds not in {4, 5, 6, 8, 10, 12}:
            raise ValueError("Agnes clip duration must be one of 4, 5, 6, 8, 10 or 12 seconds.")
        body, content_type = self._multipart({
            "prompt": prompt.strip(),
            "mode": "t2v",
            "duration": str(duration_seconds),
            "video_width": "1280",
            "video_height": "720",
            "video_size": "720P",
        })
        raw = self._request("/api/tasks/simple", "POST", body, content_type)
        try:
            payload = json.loads(raw.decode("utf-8"))
            task_id = payload.get("task_id") or payload.get("id")
            if not task_id and isinstance(payload.get("task"), dict):
                task_id = payload["task"].get("task_id") or payload["task"].get("id")
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            task_id = None
        if not isinstance(task_id, str) or not task_id.strip():
            raise AgnesServiceError("Agnes response did not include a task identifier.")
        return task_id

    def create_narrated_manuscript(
        self, manuscript_text: str, video_duration: int = 8,
        voice: str = "en-US-AriaNeural", style: str = "",
    ) -> str:
        """Submit one manuscript task; Agnes handles scene splitting, TTS and subtitles."""
        self.assert_tts_allowed()
        text = manuscript_text.strip()
        if not text or len(text) > 50000:
            raise ValueError("Manuscript text must contain 1–50000 characters.")
        if video_duration not in {5, 6, 8, 10, 12}:
            raise ValueError("Manuscript segment duration must be 5, 6, 8, 10 or 12 seconds.")
        if not voice.strip() or len(voice) > 120:
            raise ValueError("A valid TTS voice identifier is required.")
        body, content_type = self._multipart({
            "manuscript_text": text,
            "creative_name": "Northstar MediaOS narrated production",
            "style": style.strip()[:1000],
            "video_width": "768",
            "video_height": "1024",
            "video_duration": str(video_duration),
            "audio_enabled": "true",
            "audio_voice": voice.strip(),
            "audio_rate": "+0%",
            "audio_lang": "en",
            "subtitle_enabled": "true",
            "subtitle_style_mode": "fixed",
            "subtitle_font": "Arial",
            "subtitle_fontsize": "32",
            "subtitle_position": "bottom",
            "subtitle_stroke_color": "black",
            "subtitle_stroke_width": "2",
            "subtitle_bg_color": "black@0.5",
            "execution_mode": "auto",
            "link_shots": "false",
            "pause_for_scene_refs": "false",
        })
        raw = self._request("/api/tasks/manuscript", "POST", body, content_type)
        try:
            payload = json.loads(raw.decode("utf-8"))
            task_id = payload.get("task_id") or payload.get("id")
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            task_id = None
        if not isinstance(task_id, str) or not task_id.strip():
            raise AgnesServiceError("Agnes manuscript response did not include a task identifier.")
        return task_id

    def get_task(self, task_id: str) -> dict:
        if not task_id or "/" in task_id or ".." in task_id:
            raise ValueError("Invalid Agnes task identifier.")
        raw = self._request(f"/api/tasks/{task_id}")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AgnesServiceError("Agnes returned an invalid task status response.") from None
        if not isinstance(payload, dict):
            raise AgnesServiceError("Agnes returned an unexpected task status response.")
        return payload

    def download_video(self, task_id: str) -> bytes:
        if not task_id or "/" in task_id or ".." in task_id:
            raise ValueError("Invalid Agnes task identifier.")
        data = self._request(f"/api/video/{task_id}")
        if not data or not (data[4:8] == b"ftyp" or data.startswith(b"\x00\x00\x00")):
            raise AgnesServiceError("Agnes video endpoint did not return recognisable MP4 data.")
        return data
