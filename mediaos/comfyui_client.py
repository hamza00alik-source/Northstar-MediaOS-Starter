"""Read-only, loopback-only ComfyUI diagnostics adapter.

This module intentionally does not submit workflows or execute model nodes.
It is a safe connectivity/queue probe until a specific checkpoint and workflow
have passed licensing, security and hardware review.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


class ComfyUIBlocked(RuntimeError):
    pass


class ComfyUIServiceError(RuntimeError):
    pass


@dataclass(frozen=True)
class ComfyUIConfig:
    base_url: str = "http://127.0.0.1:8188"
    diagnostics_enabled: bool = False
    timeout_seconds: int = 5

    @classmethod
    def from_env(cls) -> "ComfyUIConfig":
        return cls(
            base_url=os.getenv("MEDIAOS_COMFYUI_BASE_URL", "http://127.0.0.1:8188").rstrip("/"),
            diagnostics_enabled=os.getenv("MEDIAOS_COMFYUI_DIAGNOSTICS_ENABLED", "").lower() == "true",
        )

    def assert_allowed(self) -> None:
        parsed = urlparse(self.base_url)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ComfyUIBlocked("ComfyUI diagnostics may connect only to a local loopback service.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path:
            raise ComfyUIBlocked("ComfyUI URL contains unsupported credentials or URL components.")
        if not self.diagnostics_enabled:
            raise ComfyUIBlocked("ComfyUI diagnostics are disabled.")


class ComfyUIClient:
    """Read-only status client; never posts prompts or downloads model files."""

    def __init__(self, config: ComfyUIConfig | None = None, opener=None):
        self.config = config or ComfyUIConfig.from_env()
        self._opener = opener or urlopen

    def _get_json(self, path: str) -> dict:
        self.config.assert_allowed()
        if path not in {"/system_stats", "/queue"}:
            raise ValueError("Unsupported ComfyUI diagnostics endpoint.")
        request = Request(self.config.base_url + path, headers={"Accept": "application/json"})
        try:
            with self._opener(request, timeout=self.config.timeout_seconds) as response:
                raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ComfyUIServiceError("ComfyUI diagnostics response exceeded the size limit.")
            value = json.loads(raw.decode("utf-8"))
            if not isinstance(value, dict):
                raise ComfyUIServiceError("ComfyUI returned an unexpected diagnostics response.")
            return value
        except HTTPError as exc:
            raise ComfyUIServiceError(f"ComfyUI returned HTTP {exc.code}.") from None
        except (URLError, TimeoutError, OSError) as exc:
            raise ComfyUIServiceError(f"ComfyUI is unavailable ({type(exc).__name__}).") from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ComfyUIServiceError("ComfyUI returned invalid JSON.") from None

    def status(self) -> dict:
        self.config.assert_allowed()
        stats = self._get_json("/system_stats")
        queue = self._get_json("/queue")
        devices = stats.get("devices", [])
        return {
            "connected": True,
            "execution_enabled": False,
            "workflow_submission_enabled": False,
            "devices": devices if isinstance(devices, list) else [],
            "queue_running": len(queue.get("queue_running", [])) if isinstance(queue.get("queue_running", []), list) else None,
            "queue_pending": len(queue.get("queue_pending", [])) if isinstance(queue.get("queue_pending", []), list) else None,
            "note": "Read-only diagnostics only; no workflow was submitted and no model was executed.",
        }
