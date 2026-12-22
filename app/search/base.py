from abc import ABC, abstractmethod
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.models import SearchResponse


class SearchProviderError(RuntimeError):
    """Raised when a search provider fails or is misconfigured."""


def extract_domain(url: str) -> str:
    try:
        host = urlparse(url).netloc.lower()
        return host.removeprefix("www.")
    except Exception:
        return ""


def clean_http_url(url: str | None) -> str | None:
    if not url or not isinstance(url, str):
        return None
    stripped = url.strip()
    if stripped.startswith(("https://", "http://")):
        return stripped
    return None


class SearchProvider(ABC):
    name: str

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings

    @abstractmethod
    async def search_web(self, query: str, limit: int) -> SearchResponse:
        """Return web results and optional knowledge card."""

    @abstractmethod
    async def search_images(self, query: str, limit: int) -> SearchResponse:
        """Return image search results."""


def create_search_provider(client: httpx.AsyncClient, settings: Settings) -> SearchProvider:
    from app.search.brave import BraveSearchProvider
    from app.search.serpapi import SerpApiProvider
    from app.search.serper import SerperProvider

    if settings.search_provider == "serper":
        return SerperProvider(client, settings)
    if settings.search_provider == "serpapi":
        return SerpApiProvider(client, settings)
    if settings.search_provider == "brave":
        return BraveSearchProvider(client, settings)
    raise SearchProviderError(f"Unsupported search provider: {settings.search_provider}")
