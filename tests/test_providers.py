import pytest
import httpx

from app.cache import TTLCache
from app.config import Settings
from app.handler import UpdateHandler
from app.search.brave import BraveSearchProvider
from app.search.serpapi import SerpApiProvider
from app.search.serper import SerperProvider
from app.telegram.client import TelegramClient


def test_ttl_cache_roundtrip_and_eviction():
    cache: TTLCache[str] = TTLCache(ttl_seconds=60, max_items=2)
    cache.set("a", "1")
    cache.set("b", "2")
    assert cache.get("a") == "1"
    cache.set("c", "3")
    assert cache.get("b") is None
    assert cache.get("a") == "1"
    assert cache.get("c") == "3"


@pytest.mark.asyncio
async def test_serper_web_and_image_parsing():
    settings = Settings(search_provider="serper", serper_api_key="test-key")
    provider = SerperProvider(httpx.AsyncClient(), settings)

    web_resp = provider._parse_web(
        "python",
        {
            "knowledgeGraph": {
                "title": "Python",
                "type": "Programming language",
                "description": "High-level programming language.",
                "descriptionLink": "https://www.python.org/",
                "imageUrl": "https://www.python.org/static/logo.png",
            },
            "organic": [
                {
                    "title": "Welcome to Python.org",
                    "link": "https://www.python.org/",
                    "snippet": "The official home of Python.",
                }
            ],
        },
        limit=5,
    )
    assert web_resp.knowledge is not None
    assert web_resp.knowledge.title == "Python"
    assert len(web_resp.results) == 1
    assert web_resp.results[0].display_link == "python.org"

    img_resp = provider._parse_images(
        "python",
        {
            "images": [
                {
                    "title": "Python Logo",
                    "imageUrl": "https://example.com/py.png",
                    "thumbnailUrl": "https://example.com/py_t.png",
                    "link": "https://example.com/",
                    "source": "Example",
                    "imageWidth": 512,
                    "imageHeight": 512,
                }
            ]
        },
        limit=5,
    )
    assert len(img_resp.images) == 1
    assert img_resp.images[0].image_url == "https://example.com/py.png"
    await provider.client.aclose()


@pytest.mark.asyncio
async def test_serpapi_and_brave_parsing():
    settings = Settings(serpapi_api_key="test", brave_api_key="test")
    async with httpx.AsyncClient() as client:
        serpapi = SerpApiProvider(client, settings)
        s_web = serpapi._parse_web(
            "fastapi",
            {
                "answer_box": {"title": "FastAPI", "snippet": "Modern Python web framework."},
                "organic_results": [
                    {"title": "FastAPI", "link": "https://fastapi.tiangolo.com/", "snippet": "FastAPI docs."}
                ],
            },
            limit=3,
        )
        assert s_web.knowledge is not None
        assert s_web.results[0].display_link == "fastapi.tiangolo.com"

        brave = BraveSearchProvider(client, settings)
        b_web = brave._parse_web(
            "rust",
            {
                "web": {
                    "results": [
                        {
                            "title": "Rust",
                            "url": "https://www.rust-lang.org/",
                            "description": "Fast and reliable.",
                            "thumbnail": {"src": "https://www.rust-lang.org/thumb.png"},
                        }
                    ]
                }
            },
            limit=3,
        )
        assert b_web.results[0].image_url == "https://www.rust-lang.org/thumb.png"


@pytest.mark.asyncio
async def test_handler_short_query_and_allowlist():
    captured: list[dict] = []

    class FakeTelegram(TelegramClient):
        def __init__(self):
            pass

        async def answer_inline_query(self, inline_query_id, results, cache_time=300, is_personal=False, next_offset=""):
            captured.append({"id": inline_query_id, "results": results})
            return True

    class FakeProvider:
        name = "fake"

        async def search_web(self, query, limit):
            raise AssertionError("Should not call search API for short/unauthorized query")

        async def search_images(self, query, limit):
            raise AssertionError("Should not call search API")

    settings = Settings(allowed_user_ids="42")
    handler = UpdateHandler(settings, FakeProvider(), FakeTelegram())

    await handler.handle_inline_query({"id": "q1", "query": "python", "from": {"id": 99}})
    assert captured[-1]["results"][0]["title"] == "Access restricted"

    await handler.handle_inline_query({"id": "q2", "query": "a", "from": {"id": 42}})
    assert "Type a search query" in captured[-1]["results"][0]["title"]


@pytest.mark.asyncio
async def test_handler_debounce_drops_superseded_queries():
    import asyncio
    from app.models import SearchResponse, SearchResult

    searched: list[str] = []
    answered: list[str] = []

    class FakeTelegram(TelegramClient):
        def __init__(self):
            pass

        async def answer_inline_query(self, inline_query_id, results, cache_time=300, is_personal=False, next_offset=""):
            answered.append(inline_query_id)
            return True

    class FakeProvider:
        name = "fake"

        async def search_web(self, query, limit):
            searched.append(query)
            return SearchResponse(
                query=query,
                provider="fake",
                mode="web",
                results=[SearchResult(title=query, url="https://example.com", snippet="ok", display_link="example.com")],
            )

        async def search_images(self, query, limit):
            raise AssertionError("Unused")

    settings = Settings(inline_debounce_seconds=0.1)
    handler = UpdateHandler(settings, FakeProvider(), FakeTelegram())

    t1 = asyncio.create_task(handler.handle_inline_query({"id": "q1", "query": "ta", "from": {"id": 7}}))
    await asyncio.sleep(0.02)
    t2 = asyncio.create_task(handler.handle_inline_query({"id": "q2", "query": "taj", "from": {"id": 7}}))
    await asyncio.sleep(0.02)
    t3 = asyncio.create_task(handler.handle_inline_query({"id": "q3", "query": "taj mahal", "from": {"id": 7}}))

    await asyncio.gather(t1, t2, t3)
    assert searched == ["taj mahal"]
    assert answered == ["q3"]

