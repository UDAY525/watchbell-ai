"""Factory for resolving the configured or BYOK SearchProvider."""

from __future__ import annotations

from app.config import get_settings
from app.providers.search.base import SearchProvider
from app.providers.search.brave import BraveSearchProvider
from app.providers.search.mock import MockSearchProvider
from app.providers.search.serper import SerperSearchProvider
from app.providers.search.tavily import TavilySearchProvider

_override_provider: SearchProvider | None = None


def set_search_provider_override(provider: SearchProvider | None) -> None:
    global _override_provider
    _override_provider = provider


def get_search_provider(byok_key: str | None = None) -> SearchProvider:
    if _override_provider is not None:
        return _override_provider
    settings = get_settings()
    provider_name = settings.search_provider
    if provider_name == "tavily":
        return TavilySearchProvider(byok_key or settings.tavily_api_key)
    if provider_name == "brave":
        return BraveSearchProvider(byok_key or settings.brave_api_key)
    if provider_name == "serper":
        return SerperSearchProvider(byok_key or settings.serper_api_key)
    return MockSearchProvider()
