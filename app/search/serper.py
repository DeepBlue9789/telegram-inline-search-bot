from typing import Any

from app.models import ImageResult, KnowledgeCard, SearchResponse, SearchResult
from app.search.base import SearchProvider, SearchProviderError, clean_http_url, extract_domain


class SerperProvider(SearchProvider):
    """Google Search backend via Serper.dev (supports organic, answer box, knowledge graph, and images)."""

    name = "serper"
    SEARCH_URL = "https://google.serper.dev/search"
    IMAGES_URL = "https://google.serper.dev/images"

    def _headers(self) -> dict[str, str]:
        api_key = self.settings.serper_api_key.strip()
        if not api_key:
            raise SearchProviderError("SERPER_API_KEY is not configured.")
        return {
            "X-API-KEY": api_key,
            "Content-Type": "application/json",
        }

    async def _post(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        resp = await self.client.post(url, headers=self._headers(), json=payload)
        if resp.status_code >= 400:
            raise SearchProviderError(f"Serper API error ({resp.status_code}): {resp.text[:200]}")
        return resp.json()

    async def search_web(self, query: str, limit: int) -> SearchResponse:
        payload = {
            "q": query,
            "num": limit,
            "gl": self.settings.search_country,
            "hl": self.settings.search_language,
        }
        data = await self._post(self.SEARCH_URL, payload)
        return self._parse_web(query, data, limit)

    async def search_images(self, query: str, limit: int) -> SearchResponse:
        payload = {
            "q": query,
            "num": limit,
            "gl": self.settings.search_country,
            "hl": self.settings.search_language,
        }
        data = await self._post(self.IMAGES_URL, payload)
        return self._parse_images(query, data, limit)

    def _parse_web(self, query: str, data: dict[str, Any], limit: int) -> SearchResponse:
        knowledge: KnowledgeCard | None = None

        kg = data.get("knowledgeGraph")
        answer_box = data.get("answerBox")
        if isinstance(kg, dict) and kg.get("title"):
            desc = kg.get("description") or ""
            if not desc and isinstance(answer_box, dict):
                desc = answer_box.get("snippet") or answer_box.get("answer") or ""
            knowledge = KnowledgeCard(
                title=str(kg["title"]),
                subtitle=str(kg["type"]) if kg.get("type") else None,
                description=str(desc).strip(),
                url=clean_http_url(kg.get("descriptionLink") or kg.get("website")),
                image_url=clean_http_url(kg.get("imageUrl")),
            )
        elif isinstance(answer_box, dict):
            title = answer_box.get("title") or query
            desc = answer_box.get("answer") or answer_box.get("snippet") or ""
            if desc:
                knowledge = KnowledgeCard(
                    title=str(title),
                    description=str(desc).strip(),
                    url=clean_http_url(answer_box.get("link")),
                    image_url=clean_http_url(answer_box.get("thumbnail")),
                )

        results: list[SearchResult] = []
        for item in data.get("organic", [])[:limit]:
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
                    image_url=clean_http_url(item.get("imageUrl") or item.get("thumbnailUrl")),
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
        for item in data.get("images", [])[:limit]:
            image_url = clean_http_url(item.get("imageUrl"))
            if not image_url:
                continue
            source_url = clean_http_url(item.get("link"))
            images.append(
                ImageResult(
                    title=str(item.get("title") or query).strip(),
                    image_url=image_url,
                    thumbnail_url=clean_http_url(item.get("thumbnailUrl")) or image_url,
                    source_url=source_url,
                    source_name=str(item.get("source") or (extract_domain(source_url) if source_url else "")).strip() or None,
                    width=item.get("imageWidth") if isinstance(item.get("imageWidth"), int) else None,
                    height=item.get("imageHeight") if isinstance(item.get("imageHeight"), int) else None,
                )
            )
        return SearchResponse(
            query=query,
            provider=self.name,
            mode="image",
            images=images,
        )
