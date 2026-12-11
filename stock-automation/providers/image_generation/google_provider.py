"""Google (Gemini API) image generation provider — Imagen models.

Real HTTP calls against the Generative Language API
(https://generativelanguage.googleapis.com). Requires GOOGLE_API_KEY.
"""
from __future__ import annotations

import base64
import os
import time
import uuid

import requests

from core.common.retry import PermanentError, with_retry
from providers.image_generation.base import (
    GeneratedImage,
    GenerationFailedError,
    ImageGenerationProvider,
    ImageGenerationRequest,
    ProviderUnavailableError,
)

_ASPECT_SUPPORTED = {"1:1", "3:4", "4:3", "9:16", "16:9"}
_ASPECT_FALLBACK = {"4:5": "3:4", "3:2": "4:3"}

API_URL_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:predict"
)


class GoogleImageProvider(ImageGenerationProvider):
    name = "google"

    def __init__(self, model: str = "imagen-4.0-generate-001", timeout: int = 120):
        self.model = model
        self.timeout = timeout
        self.api_key = os.environ.get("GOOGLE_API_KEY")

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _aspect_for(self, aspect_ratio: str) -> str:
        if aspect_ratio in _ASPECT_SUPPORTED:
            return aspect_ratio
        return _ASPECT_FALLBACK.get(aspect_ratio, "1:1")

    @with_retry(max_attempts=4, base_delay=2.0)
    def _call_api(self, payload: dict) -> dict:
        url = API_URL_TEMPLATE.format(model=self.model)
        resp = requests.post(
            url,
            params={"key": self.api_key},
            json=payload,
            timeout=self.timeout,
        )
        if resp.status_code in (401, 403):
            raise PermanentError(f"Google API auth rejected ({resp.status_code}): {resp.text[:300]}")
        if resp.status_code == 400:
            raise PermanentError(f"Google API rejected request ({resp.status_code}): {resp.text[:500]}")
        if resp.status_code >= 400:
            exc = GenerationFailedError(f"Google API error {resp.status_code}: {resp.text[:500]}")
            exc.status_code = resp.status_code  # type: ignore[attr-defined]
            raise exc
        return resp.json()

    def generate(self, request: ImageGenerationRequest, out_dir: str) -> list[GeneratedImage]:
        if not self.is_configured():
            raise ProviderUnavailableError(
                "GOOGLE_API_KEY is not set. Set it (see .env.example) to use the "
                "google image generation provider, or configure a different "
                "provider in config/providers.yaml."
            )

        aspect = self._aspect_for(request.aspect_ratio)
        full_prompt = request.prompt
        if request.style:
            full_prompt = f"{full_prompt}. Style: {request.style}."
        if request.negative_prompt:
            full_prompt += f" Avoid: {request.negative_prompt}."

        payload = {
            "instances": [{"prompt": full_prompt}],
            "parameters": {
                "sampleCount": request.n,
                "aspectRatio": aspect,
            },
        }

        try:
            data = self._call_api(payload)
        except PermanentError as exc:
            raise ProviderUnavailableError(str(exc)) from exc

        os.makedirs(out_dir, exist_ok=True)
        predictions = data.get("predictions", [])
        results: list[GeneratedImage] = []
        for pred in predictions:
            b64 = pred.get("bytesBase64Encoded")
            if not b64:
                raise GenerationFailedError("Google API response missing image bytes")
            img_bytes = base64.b64decode(b64)
            fname = f"google_{int(time.time())}_{uuid.uuid4().hex[:8]}.png"
            fpath = os.path.join(out_dir, fname)
            with open(fpath, "wb") as f:
                f.write(img_bytes)
            results.append(
                GeneratedImage(
                    provider=self.name,
                    model=self.model,
                    file_path=fpath,
                    prompt=request.prompt,
                    revised_prompt=None,
                    aspect_ratio=request.aspect_ratio,
                    width=0,
                    height=0,
                )
            )
        if not results:
            raise GenerationFailedError("Google API returned no predictions")
        return results
