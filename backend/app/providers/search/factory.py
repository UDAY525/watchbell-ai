"""Factory for resolving the configured or BYOK SearchProvider (real providers only)."""

from __future__ import annotations

from app.config import get_settings
from app.errors import AppError
from app.providers.search.base import SearchProvider
from app.providers.search.brave import BraveSearchProvider
from app.providers.search.gemini_grounding import GeminiGroundingSearchProvider
from app.providers.search.serper import SerperSearchProvider
from app.providers.search.tavily import TavilySearchProvider

_override_provider: SearchProvider | None = None


def set_search_provider_override(provider: SearchProvider | None) -> None:
    """Test-only hook for injecting fake providers in automated test suites."""
    global _override_provider
    _override_provider = provider


def get_search_provider(byok_key: str | None = None) -> SearchProvider:
    if _override_provider is not None:
        return _override_provider
    settings = get_settings()
    provider_name = settings.search_provider
    if provider_name == "gemini_grounding":
        key = byok_key or settings.gemini_api_key
        if not key:
            raise AppError(
                status=503,
                title="Search Provider Not Configured",
                detail="GEMINI_API_KEY is missing. Set GEMINI_API_KEY in .env to enable live Google Search.",
                error_type="https://watchbell.app/errors/provider-not-configured",
            )
        return GeminiGroundingSearchProvider(api_key=key, model=settings.gemini_model)
    if provider_name == "tavily":
        key = byok_key or settings.tavily_api_key
        if not key:
            raise AppError(
                status=503,
                title="Search Provider Not Configured",
                detail="TAVILY_API_KEY is missing. Set TAVILY_API_KEY in .env.",
                error_type="https://watchbell.app/errors/provider-not-configured",
            )
        return TavilySearchProvider(key)
    if provider_name == "brave":
        key = byok_key or settings.brave_api_key
        if not key:
            raise AppError(
                status=503,
                title="Search Provider Not Configured",
                detail="BRAVE_API_KEY is missing. Set BRAVE_API_KEY in .env.",
                error_type="https://watchbell.app/errors/provider-not-configured",
            )
        return BraveSearchProvider(key)
    key = byok_key or settings.serper_api_key
    if not key:
        raise AppError(
            status=503,
            title="Search Provider Not Configured",
            detail="SERPER_API_KEY is missing. Set SERPER_API_KEY in .env.",
            error_type="https://watchbell.app/errors/provider-not-configured",
        )
    return SerperSearchProvider(key)
