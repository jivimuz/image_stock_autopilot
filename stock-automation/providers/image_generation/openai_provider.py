"""OpenAI image generation provider (gpt-image-1 / DALL-E 3 Images API).

Real HTTP calls against https://api.openai.com/v1/images/generations.
Requires OPENAI_API_KEY. Commercial usage of API-generated images is
permitted by OpenAI's usage policies for the account holder, but this
provider does not itself verify your specific OpenAI plan/terms — the
compliance workflow (Workflow G) requires a human to confirm this once
per account before the pipeline is allowed to treat the output as
submission-ready.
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

_ASPECT_TO_SIZE = {
    "1:1": "1024x1024",
    "3:2": "1536x1024",
    "4:5": "1024x1536",
    "16:9": "1536x1024",
    "9:16": "1024x1536",
}

API_URL = "https://api.openai.com/v1/images/generations"


class OpenAIImageProvider(ImageGenerationProvider):
    name = "openai"

    def __init__(self, model: str = "gpt-image-1", timeout: int = 120):
        self.model = model
        self.timeout = timeout
        self.api_key = os.environ.get("OPENAI_API_KEY")

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _size_for(self, aspect_ratio: str) -> str:
        return _ASPECT_TO_SIZE.get(aspect_ratio, "1024x1024")

    @with_retry(max_attempts=4, base_delay=2.0)
    def _call_api(self, payload: dict) -> dict:
        resp = requests.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.timeout,
        )
        if resp.status_code in (401, 403):
            raise PermanentError(f"OpenAI auth rejected ({resp.status_code}): {resp.text[:300]}")
        if resp.status_code == 400:
            raise PermanentError(f"OpenAI rejected request ({resp.status_code}): {resp.text[:500]}")
        if resp.status_code >= 400:
            exc = GenerationFailedError(f"OpenAI API error {resp.status_code}: {resp.text[:500]}")
            exc.status_code = resp.status_code  # type: ignore[attr-defined]
            raise exc
        return resp.json()

    def generate(self, request: ImageGenerationRequest, out_dir: str) -> list[GeneratedImage]:
        if not self.is_configured():
            raise ProviderUnavailableError(
                "OPENAI_API_KEY is not set. Set it (see .env.example) to use the "
                "openai image generation provider, or configure a different "
                "provider in config/providers.yaml."
            )

        size = self._size_for(request.aspect_ratio)
        full_prompt = request.prompt
        if request.style:
            full_prompt = f"{full_prompt}. Style: {request.style}."
        if request.negative_prompt:
            full_prompt += f" Avoid: {request.negative_prompt}."

        payload = {
            "model": self.model,
            "prompt": full_prompt,
            "size": size,
            "n": request.n,
            "quality": "high",
        }

        try:
            data = self._call_api(payload)
        except PermanentError as exc:
            raise ProviderUnavailableError(str(exc)) from exc

        os.makedirs(out_dir, exist_ok=True)
        results: list[GeneratedImage] = []
        for item in data.get("data", []):
            b64 = item.get("b64_json")
            if not b64:
                raise GenerationFailedError("OpenAI response missing image data (b64_json)")
            img_bytes = base64.b64decode(b64)
            fname = f"openai_{int(time.time())}_{uuid.uuid4().hex[:8]}.png"
            fpath = os.path.join(out_dir, fname)
            with open(fpath, "wb") as f:
                f.write(img_bytes)
            w, h = (int(x) for x in size.split("x"))
            results.append(
                GeneratedImage(
                    provider=self.name,
                    model=self.model,
                    file_path=fpath,
                    prompt=request.prompt,
                    revised_prompt=item.get("revised_prompt"),
                    aspect_ratio=request.aspect_ratio,
                    width=w,
                    height=h,
                    raw_response_id=data.get("created"),
                )
            )
        if not results:
            raise GenerationFailedError("OpenAI API returned no images")
        return results
