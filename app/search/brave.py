from typing import Any

from app.models import ImageResult, SearchResponse, SearchResult
from app.search.base import SearchProvider, SearchProviderError, clean_http_url, extract_domain


class BraveSearchProvider(SearchProvider):
    """Alternative web and image search backend via Brave Search API."""

    name = "brave"
    WEB_URL = "https://api.search.brave.com/res/v1/web/search"
    IMAGES_URL = "https://api.search.brave.com/res/v1/images/search"

    def _headers(self) -> dict[str, str]:
        api_key = self.settings.brave_api_key.strip()
        if not api_key:
            raise SearchProviderError("BRAVE_API_KEY is not configured.")
        return {
            "Accept": "application/json",
            "X-Subscription-Token": api_key,
        }

    async def _get(self, url: str, params: dict[str, Any]) -> dict[str, Any]:
        resp = await self.client.get(url, headers=self._headers(), params=params)
        if resp.status_code >= 400:
            raise SearchProviderError(f"Brave Search API error ({resp.status_code}): {resp.text[:200]}")
        return resp.json()

    async def search_web(self, query: str, limit: int) -> SearchResponse:
        params = {
            "q": query,
            "count": limit,
            "country": self.settings.search_country,
            "search_lang": self.settings.search_language,
        }
        data = await self._get(self.WEB_URL, params)
        return self._parse_web(query, data, limit)

    async def search_images(self, query: str, limit: int) -> SearchResponse:
        params = {
            "q": query,
            "count": limit,
            "country": self.settings.search_country,
            "search_lang": self.settings.search_language,
        }
        data = await self._get(self.IMAGES_URL, params)
        return self._parse_images(query, data, limit)

    def _parse_web(self, query: str, data: dict[str, Any], limit: int) -> SearchResponse:
        results: list[SearchResult] = []
        web = data.get("web", {})
        for item in web.get("results", [])[:limit]:
            url = clean_http_url(item.get("url"))
            title = str(item.get("title") or "").strip()
            if not url or not title:
                continue
            thumb = None
            if isinstance(item.get("thumbnail"), dict):
                thumb = clean_http_url(item["thumbnail"].get("src"))
            results.append(
                SearchResult(
                    title=title,
                    url=url,
                    snippet=str(item.get("description") or "").strip(),
                    display_link=extract_domain(url),
                    image_url=thumb,
                    date=str(item["age"]) if item.get("age") else None,
                )
            )
        return SearchResponse(query=query, provider=self.name, mode="web", results=results)

    def _parse_images(self, query: str, data: dict[str, Any], limit: int) -> SearchResponse:
        images: list[ImageResult] = []
        for item in data.get("results", [])[:limit]:
            props = item.get("properties") if isinstance(item.get("properties"), dict) else {}
            thumb = item.get("thumbnail") if isinstance(item.get("thumbnail"), dict) else {}
            image_url = clean_http_url(props.get("url") or thumb.get("src"))
            if not image_url:
                continue
            source_url = clean_http_url(item.get("url"))
            images.append(
                ImageResult(
                    title=str(item.get("title") or query).strip(),
                    image_url=image_url,
                    thumbnail_url=clean_http_url(thumb.get("src")) or image_url,
                    source_url=source_url,
                    source_name=str(item.get("source") or (extract_domain(source_url) if source_url else "")).strip() or None,
                    width=props.get("width") if isinstance(props.get("width"), int) else None,
                    height=props.get("height") if isinstance(props.get("height"), int) else None,
                )
            )
        return SearchResponse(query=query, provider=self.name, mode="image", images=images)
