"""Provider-agnostic interface for text-to-image generation.

Both skills generate images only through this interface. Adding a new
provider later means writing one class here and registering it in
`registry.py` — nothing in core/ or the skills needs to change.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class ProviderUnavailableError(RuntimeError):
    """Raised when a provider is selected but has no usable credentials
    or its SDK/dependency is not installed. Callers must stop and report
    this to the user rather than silently falling back or fabricating
    an image."""


class GenerationFailedError(RuntimeError):
    """Raised when the provider's API call itself failed (after retries)."""


@dataclass
class ImageGenerationRequest:
    prompt: str
    negative_prompt: str | None = None
    aspect_ratio: str = "4:5"  # one of the configured aspect ratios
    width: int | None = None
    height: int | None = None
    style: str = "photorealistic stock photography"
    seed: int | None = None
    n: int = 1
    metadata: dict = field(default_factory=dict)  # free-form, for audit trail


@dataclass
class GeneratedImage:
    provider: str
    model: str
    file_path: str
    prompt: str
    revised_prompt: str | None
    aspect_ratio: str
    width: int
    height: int
    raw_response_id: str | None = None


class ImageGenerationProvider(ABC):
    name: str = "base"

    @abstractmethod
    def is_configured(self) -> bool:
        """True if credentials/config needed to actually call this
        provider are present. Must not perform a network call."""

    @abstractmethod
    def generate(self, request: ImageGenerationRequest, out_dir: str) -> list[GeneratedImage]:
        """Generate one or more images and save them to `out_dir`.

        Must raise ProviderUnavailableError if not configured, or
        GenerationFailedError if the API call fails after retries.
        Must never return a fabricated/placeholder image path."""
