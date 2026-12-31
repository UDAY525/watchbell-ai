"""Factory for resolving the configured or BYOK LlmProvider (real Gemini only)."""

from __future__ import annotations

from app.config import get_settings
from app.errors import AppError
from app.providers.llm.base import LlmProvider
from app.providers.llm.gemini import GeminiLlmProvider

_override_llm: LlmProvider | None = None


def set_llm_provider_override(provider: LlmProvider | None) -> None:
    """Test-only hook for injecting fake LLM providers in automated test suites."""
    global _override_llm
    _override_llm = provider


def get_llm_provider(byok_key: str | None = None) -> LlmProvider:
    if _override_llm is not None:
        return _override_llm
    settings = get_settings()
    key = byok_key or settings.gemini_api_key
    if not key:
        raise AppError(
            status=503,
            title="AI Provider Not Configured",
            detail="GEMINI_API_KEY is missing. Set GEMINI_API_KEY in .env to enable live AI parsing and verification.",
            error_type="https://watchbell.app/errors/provider-not-configured",
        )
    return GeminiLlmProvider(api_key=key, model=settings.gemini_model)
