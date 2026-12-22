from typing import Any

from app.models import ImageResult, KnowledgeCard, SearchResponse, SearchResult
from app.search.base import SearchProvider, SearchProviderError, clean_http_url, extract_domain


class SerpApiProvider(SearchProvider):
    """Google Search backend via SerpApi (organic, knowledge graph, answer box, and images)."""

    name = "serpapi"
    ENDPOINT = "https://serpapi.com/search.json"

    def _base_params(self, query: str) -> dict[str, Any]:
        api_key = self.settings.serpapi_api_key.strip()
        if not api_key:
            raise SearchProviderError("SERPAPI_API_KEY is not configured.")
        return {
            "api_key": api_key,
            "q": query,
            "gl": self.settings.search_country,
            "hl": self.settings.search_language,
        }

    async def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        resp = await self.client.get(self.ENDPOINT, params=params)
        if resp.status_code >= 400:
            raise SearchProviderError(f"SerpApi error ({resp.status_code}): {resp.text[:200]}")
        return resp.json()

    async def search_web(self, query: str, limit: int) -> SearchResponse:
        params = self._base_params(query) | {"engine": "google", "num": limit}
        data = await self._get(params)
        return self._parse_web(query, data, limit)

    async def search_images(self, query: str, limit: int) -> SearchResponse:
        params = self._base_params(query) | {"engine": "google_images"}
        data = await self._get(params)
        return self._parse_images(query, data, limit)

    def _parse_web(self, query: str, data: dict[str, Any], limit: int) -> SearchResponse:
        knowledge: KnowledgeCard | None = None
        kg = data.get("knowledge_graph")
        answer_box = data.get("answer_box")

        if isinstance(kg, dict) and kg.get("title"):
            knowledge = KnowledgeCard(
                title=str(kg["title"]),
                subtitle=str(kg["type"]) if kg.get("type") else None,
                description=str(kg.get("description") or "").strip(),
                url=clean_http_url(kg.get("source", {}).get("link") if isinstance(kg.get("source"), dict) else kg.get("website")),
                image_url=clean_http_url(kg.get("header_images", [{}])[0].get("image") if isinstance(kg.get("header_images"), list) and kg.get("header_images") else None),
            )
        elif isinstance(answer_box, dict):
            desc = answer_box.get("answer") or answer_box.get("snippet") or ""
            if desc:
                knowledge = KnowledgeCard(
                    title=str(answer_box.get("title") or query),
                    description=str(desc).strip(),
                    url=clean_http_url(answer_box.get("link")),
                    image_url=clean_http_url(answer_box.get("thumbnail")),
                )

        results: list[SearchResult] = []
        for item in data.get("organic_results", [])[:limit]:
            url = clean_http_url(item.get("link"))
            title = str(item.get("title") or "").strip()
            if not url or not title:
                continue
            results.append(
                SearchResult(
                    title=title,
                    url=url,
                    snippet=str(item.get("snippet") or "").strip(),
                    display_link=extract_domain(url),
                    image_url=clean_http_url(item.get("thumbnail")),
                    date=str(item["date"]) if item.get("date") else None,
                )
            )

        return SearchResponse(
            query=query,
            provider=self.name,
            mode="web",
            knowledge=knowledge,
            results=results,
        )

    def _parse_images(self, query: str, data: dict[str, Any], limit: int) -> SearchResponse:
        images: list[ImageResult] = []
        for item in data.get("images_results", [])[:limit]:
            image_url = clean_http_url(item.get("original"))
            if not image_url:
                continue
            source_url = clean_http_url(item.get("link"))
            images.append(
                ImageResult(
                    title=str(item.get("title") or query).strip(),
                    image_url=image_url,
                    thumbnail_url=clean_http_url(item.get("thumbnail")) or image_url,
                    source_url=source_url,
                    source_name=str(item.get("source") or (extract_domain(source_url) if source_url else "")).strip() or None,
                    width=item.get("original_width") if isinstance(item.get("original_width"), int) else None,
                    height=item.get("original_height") if isinstance(item.get("original_height"), int) else None,
                )
            )
        return SearchResponse(
            query=query,
            provider=self.name,
            mode="image",
            images=images,
        )
