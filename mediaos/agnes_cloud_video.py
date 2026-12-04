"""Agnes Video 2.5 Flash hosted API adapter.

This adapter calls the user's configured Agnes account only after explicit
per-request consent and local policy switches. API keys are read from the
process environment and are never accepted in request payloads or logged.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen


class AgnesCloudBlocked(RuntimeError):
    pass


class AgnesCloudServiceError(RuntimeError):
    pass


@dataclass(frozen=True)
class AgnesCloudConfig:
    api_key: str = ""
    base_url: str = "https://apihub.agnes-ai.com/v1"
    enabled: bool = False
    terms_reviewed: bool = False
    commercial_use_allowed: bool = False
    timeout_seconds: int = 60

    @classmethod
    def from_env(cls) -> "AgnesCloudConfig":
        return cls(
            api_key=os.getenv("AGNES_API_KEY", ""),
            base_url=os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1").rstrip("/"),
            enabled=os.getenv("MEDIAOS_AGNES_CLOUD_ENABLED", "").lower() == "true",
            terms_reviewed=os.getenv("MEDIAOS_AGNES_TERMS_REVIEWED", "").lower() == "true",
            commercial_use_allowed=os.getenv("MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED", "").lower() == "true",
        )

    def assert_allowed(self, *, confirm: bool = False, require_key: bool = True) -> None:
        if not confirm:
            raise AgnesCloudBlocked("Explicit confirmation is required before contacting the hosted video service.")
        if not self.enabled:
            raise AgnesCloudBlocked("Agnes hosted video is disabled. Enable it explicitly in the local environment.")
        if not self.terms_reviewed:
            raise AgnesCloudBlocked("Review the current Agnes service terms before enabling hosted generation.")
        if not self.commercial_use_allowed:
            raise AgnesCloudBlocked("Commercial-use permission has not been confirmed in the Agnes service terms.")
        parsed = urlparse(self.base_url)
        allowed = {
            "https://apihub.agnes-ai.com/v1",
            "https://apihub.agnes-ai.cn/v1",
        }
        if self.base_url not in allowed or parsed.scheme != "https" or not parsed.hostname:
            raise AgnesCloudBlocked("Agnes base URL must be one of the documented international HTTPS endpoints.")
        if require_key and not self.api_key.strip():
            raise AgnesCloudBlocked("AGNES_API_KEY is not configured in the local environment.")


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AgnesCloudVideoClient:
    """Synchronous client for Agnes Video 2.5 Flash create-and-poll API."""

    model = "agnes-video-2.5-flash"
    aspect_ratios = {"16:9", "9:16", "1:1", "4:3", "3:4", "21:9"}

    def __init__(self, config: AgnesCloudConfig | None = None, opener=None):
        self.config = config or AgnesCloudConfig.from_env()
        self._opener = opener or urlopen
        self._download_opener = opener or build_opener(_RejectRedirects()).open

    def _request(self, url: str, *, method: str = "GET", body: dict | None = None) -> dict:
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener(request, timeout=self.config.timeout_seconds) as response:
                raw = response.read()
        except HTTPError as exc:
            # Never include upstream response text: it may contain private diagnostics.
            raise AgnesCloudServiceError(f"Agnes API returned HTTP {exc.code}.") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise AgnesCloudServiceError(f"Agnes API connection failed ({type(exc).__name__}).") from None
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AgnesCloudServiceError("Agnes API returned a non-JSON response.") from None
        if not isinstance(payload, dict):
            raise AgnesCloudServiceError("Agnes API returned an unexpected response shape.")
        return payload

    @staticmethod
    def _validate_image_url(value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("Reference images must use public HTTPS URLs; local paths and credentials are not accepted.")
        return value

    def create_video(
        self,
        prompt: str,
        *,
        seconds: int = 5,
        mode: str = "text",
        aspect_ratio: str = "16:9",
        images: list[str] | None = None,
        first_frame: str | None = None,
        last_frame: str | None = None,
        confirm_external_generation: bool = False,
    ) -> dict:
        self.config.assert_allowed(confirm=confirm_external_generation)
        if not prompt.strip() or len(prompt) > 10000:
            raise ValueError("Prompt must contain 1–10000 characters.")
        if seconds < 4 or seconds > 12:
            raise ValueError("Agnes Flash supports clip durations from 4 to 12 seconds.")
        if mode not in {"text", "reference", "keyframe"}:
            raise ValueError("Mode must be text, reference or keyframe.")
        if aspect_ratio not in self.aspect_ratios:
            raise ValueError("Unsupported aspect ratio.")
        images = images or []
        if len(images) > 5:
            raise ValueError("Agnes Flash accepts at most five reference images.")
        images = [self._validate_image_url(item) for item in images]
        if mode == "text" and (images or first_frame or last_frame):
            raise ValueError("Text mode cannot include reference images or keyframes.")
        if mode == "reference" and (not images or first_frame or last_frame):
            raise ValueError("Reference mode requires images and does not accept keyframes.")
        if mode == "keyframe":
            if images or not (first_frame or last_frame):
                raise ValueError("Keyframe mode requires a first_frame or last_frame and does not accept images.")
            if first_frame:
                first_frame = self._validate_image_url(first_frame)
            if last_frame:
                last_frame = self._validate_image_url(last_frame)

        payload = {
            "model": self.model,
            "prompt": prompt.strip(),
            "seconds": str(seconds),
            "mode": mode,
            "size": "720P",
            "aspect_ratio": aspect_ratio,
            "n": 1,
        }
        if mode == "reference":
            payload["images"] = images
        if mode == "keyframe":
            if first_frame:
                payload["first_frame"] = first_frame
            if last_frame:
                payload["last_frame"] = last_frame

        result = self._request(self.config.base_url + "/videos", method="POST", body=payload)
        video_id = result.get("video_id") or result.get("task_id") or result.get("id")
        if not isinstance(video_id, str) or not video_id.strip():
            raise AgnesCloudServiceError("Agnes create response did not include video_id, task_id or id.")
        return {
            "provider": "agnes",
            "model": self.model,
            "video_id": video_id,
            "status": result.get("status", "submitted"),
            "task_id": result.get("task_id") or result.get("id"),
            "hosted_inference": True,
            "billing_note": "Flash is currently documented as promotional/free in Agnes materials; verify current quota and price in your account before each production run.",
        }

    def get_video(self, video_id: str, *, confirm_external_generation: bool = False) -> dict:
        self.config.assert_allowed(confirm=confirm_external_generation)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", video_id or ""):
            raise ValueError("Invalid Agnes video_id.")
        query = urlencode({"video_id": video_id, "model_name": self.model})
        poll_url = self.config.base_url.removesuffix("/v1") + "/agnesapi?" + query
        result = self._request(poll_url)
        status = result.get("status")
        return {
            "provider": "agnes",
            "model": self.model,
            "video_id": video_id,
            "status": status,
            "progress": result.get("progress"),
            "url": result.get("url") or result.get("video_url"),
            "error": result.get("error") if status == "failed" else None,
            "hosted_inference": True,
        }

    def download_video(self, video_url: str, *, max_bytes: int = 500_000_000) -> bytes:
        """Download a completed result only from the Agnes output CDN."""
        parsed = urlparse(video_url or "")
        host = (parsed.hostname or "").lower()
        if (
            parsed.scheme != "https"
            or not host.endswith(".agnes-ai.space")
            or parsed.username or parsed.password
            or parsed.port not in (None, 443)
            or not parsed.path.lower().endswith(".mp4")
        ):
            raise ValueError("Agnes result must be an HTTPS MP4 on the Agnes output CDN.")
        request = Request(video_url, headers={"Accept": "video/mp4, application/octet-stream"})
        try:
            with self._download_opener(request, timeout=self.config.timeout_seconds) as response:
                length = response.headers.get("Content-Length")
                if length and int(length) > max_bytes:
                    raise AgnesCloudServiceError("Agnes result exceeds the 500 MB download limit.")
                data = response.read(max_bytes + 1)
        except HTTPError as exc:
            raise AgnesCloudServiceError(f"Agnes video download returned HTTP {exc.code}.") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise AgnesCloudServiceError(f"Agnes video download failed ({type(exc).__name__}).") from None
        if len(data) > max_bytes:
            raise AgnesCloudServiceError("Agnes result exceeds the 500 MB download limit.")
        if len(data) < 12 or data[4:8] != b"ftyp":
            raise AgnesCloudServiceError("Agnes result did not contain a valid MP4 file.")
        return data
