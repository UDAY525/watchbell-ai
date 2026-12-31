"""Factory for resolving the configured or BYOK LlmProvider."""

from __future__ import annotations

from app.config import get_settings
from app.providers.llm.base import LlmProvider
from app.providers.llm.gemini import GeminiLlmProvider
from app.providers.llm.mock import MockLlmProvider

_override_llm: LlmProvider | None = None


def set_llm_provider_override(provider: LlmProvider | None) -> None:
    global _override_llm
    _override_llm = provider


def get_llm_provider(byok_key: str | None = None) -> LlmProvider:
    if _override_llm is not None:
        return _override_llm
    settings = get_settings()
    if settings.llm_provider == "gemini":
        return GeminiLlmProvider(
            api_key=byok_key or settings.gemini_api_key,
            model=settings.gemini_model,
        )
    return MockLlmProvider()
