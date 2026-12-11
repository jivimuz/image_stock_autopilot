"""Provider registry/factory, driven by config/providers.yaml.

Usage:
    from providers.image_generation.registry import get_configured_provider
    provider = get_configured_provider()  # first configured provider in priority order
"""
from __future__ import annotations

import yaml

from core.common.paths import CONFIG_DIR
from providers.image_generation.base import ImageGenerationProvider, ProviderUnavailableError
from providers.image_generation.google_provider import GoogleImageProvider
from providers.image_generation.openai_provider import OpenAIImageProvider

_PROVIDER_CLASSES: dict[str, type[ImageGenerationProvider]] = {
    "openai": OpenAIImageProvider,
    "google": GoogleImageProvider,
}


def register_provider(key: str, cls: type[ImageGenerationProvider]) -> None:
    """Add a new provider at runtime without touching this file's callers."""
    _PROVIDER_CLASSES[key] = cls


def load_providers_config() -> dict:
    path = CONFIG_DIR / "providers.yaml"
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def build_provider(key: str, cfg: dict) -> ImageGenerationProvider:
    cls = _PROVIDER_CLASSES.get(key)
    if cls is None:
        raise ValueError(f"Unknown image generation provider '{key}'. "
                          f"Known: {sorted(_PROVIDER_CLASSES)}")
    model = cfg.get("models", {}).get(key)
    kwargs = {"model": model} if model else {}
    return cls(**kwargs)


def get_configured_provider() -> ImageGenerationProvider:
    """Return the first provider in `image_generation.priority` that has
    usable credentials. Raises ProviderUnavailableError listing every
    provider that was tried if none is configured."""
    cfg = load_providers_config()
    gen_cfg = cfg.get("image_generation", {})
    priority: list[str] = gen_cfg.get("priority", list(_PROVIDER_CLASSES))

    tried = []
    for key in priority:
        provider = build_provider(key, gen_cfg)
        tried.append(key)
        if provider.is_configured():
            return provider

    raise ProviderUnavailableError(
        "No image generation provider is configured. Tried (in priority order): "
        + ", ".join(tried)
        + ". Set OPENAI_API_KEY and/or GOOGLE_API_KEY, or add a new provider "
        "via providers.image_generation.registry.register_provider()."
    )


def list_available_providers() -> list[str]:
    cfg = load_providers_config()
    gen_cfg = cfg.get("image_generation", {})
    priority: list[str] = gen_cfg.get("priority", list(_PROVIDER_CLASSES))
    available = []
    for key in priority:
        provider = build_provider(key, gen_cfg)
        if provider.is_configured():
            available.append(key)
    return available
