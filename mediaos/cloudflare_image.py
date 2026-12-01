"""Fail-closed Cloudflare Workers AI image adapter.

No request can be sent unless credentials and all local approval gates are present.
This module is deliberately not wired to a public API route.
"""
from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4


MODEL_ID = "@cf/black-forest-labs/flux-1-schnell"
API_ROOT = "https://api.cloudflare.com/client/v4"


class CloudflareProviderBlocked(RuntimeError):
    """Raised when the provider is not explicitly cleared for use."""


@dataclass(frozen=True)
class CloudflareConfig:
    account_id: str
    api_token: str
    enabled: bool
    free_plan_confirmed: bool
    terms_approved: bool
    user_approved: bool
    timeout_seconds: int = 90

    @classmethod
    def from_env(cls) -> "CloudflareConfig":
        return cls(
            account_id=os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip(),
            api_token=os.getenv("CLOUDFLARE_API_TOKEN", "").strip(),
            enabled=os.getenv("MEDIAOS_CLOUDFLARE_PROVIDER_ENABLED", "").lower() == "true",
            free_plan_confirmed=os.getenv("MEDIAOS_CLOUDFLARE_FREE_PLAN_CONFIRMED", "").lower() == "true",
            terms_approved=os.getenv("MEDIAOS_CLOUDFLARE_TERMS_APPROVED", "").lower() == "true",
            user_approved=os.getenv("MEDIAOS_CLOUDFLARE_USER_APPROVED", "").lower() == "true",
        )

    def assert_allowed(self) -> None:
        if not self.enabled:
            raise CloudflareProviderBlocked("Cloudflare image generation is disabled.")
        if not self.account_id or not self.api_token:
            raise CloudflareProviderBlocked("Cloudflare account credentials are missing.")
        if not self.free_plan_confirmed:
            raise CloudflareProviderBlocked("Workers Free plan has not been confirmed.")
        if not self.terms_approved:
            raise CloudflareProviderBlocked("Hosted-service terms have not been approved.")
        if not self.user_approved:
            raise CloudflareProviderBlocked("Explicit user approval has not been recorded.")


class CloudflareWorkersAIImageProvider:
    """Synchronous image adapter; intentionally absent from public API routes."""

    provider_id = "cloudflare-workers-ai-flux-schnell"

    def __init__(self, config: CloudflareConfig | None = None, opener=None):
        self.config = config or CloudflareConfig.from_env()
        self._opener = opener or urlopen
        self._results: dict[str, bytes] = {}
        self._statuses: dict[str, str] = {}

    def generate(self, prompt: str, negative_prompt: str = "", references: list[str] | None = None) -> str:
        self.config.assert_allowed()
        if not prompt.strip():
            raise ValueError("prompt must not be empty")
        if references:
            raise ValueError("FLUX.1 schnell text-to-image adapter does not accept reference images")
        # Negative prompts are folded into the prompt because this endpoint's
        # documented text-to-image input is prompt-based.
        full_prompt = prompt.strip()
        if negative_prompt.strip():
            full_prompt += "\nAvoid: " + negative_prompt.strip()

        url = f"{API_ROOT}/accounts/{self.config.account_id}/ai/run/{MODEL_ID}"
        payload = json.dumps({"prompt": full_prompt}).encode("utf-8")
        request = Request(
            url,
            data=payload,
            headers={
                "Authorization": f"Bearer {self.config.api_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with self._opener(request, timeout=self.config.timeout_seconds) as response:
                body = response.read()
        except HTTPError as exc:
            # Do not surface response bodies which may contain account details.
            raise RuntimeError(f"Cloudflare inference failed with HTTP {exc.code}") from None
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"Cloudflare inference request failed: {type(exc).__name__}") from None

        try:
            data = json.loads(body.decode("utf-8"))
            image_b64 = data["result"]["image"]
            image_bytes = base64.b64decode(image_b64, validate=True)
        except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            raise RuntimeError("Cloudflare returned an unrecognised image response") from None
        if not image_bytes:
            raise RuntimeError("Cloudflare returned an empty image")
        job_id = str(uuid4())
        self._results[job_id] = image_bytes
        self._statuses[job_id] = "completed"
        return job_id

    def status(self, job_id: str) -> str:
        return self._statuses.get(job_id, "not_found")

    def fetch_result(self, job_id: str) -> bytes:
        if job_id not in self._results:
            raise KeyError("Image generation result not found")
        return self._results[job_id]
