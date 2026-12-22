import httpx
import pytest

from app.config import Settings
from app.models import KnowledgeCard, SearchResponse, SearchResult
from app.summarizer import Summarizer
from app.telegram.formatter import format_search_response


def _sample_response() -> SearchResponse:
    return SearchResponse(
        query="when was taj mahal built",
        provider="serpapi",
        mode="web",
        knowledge=KnowledgeCard(
            title="Taj Mahal",
            subtitle="Mausoleum in Agra, India",
            description="An ivory-white marble mausoleum commissioned in 1631.",
            url="https://en.wikipedia.org/wiki/Taj_Mahal",
            image_url="https://upload.wikimedia.org/taj.jpg",
        ),
        results=[
            SearchResult(
                title="Taj Mahal - Wikipedia",
                url="https://en.wikipedia.org/wiki/Taj_Mahal",
                snippet="Construction began in 1632 and was completed around 1648.",
                display_link="en.wikipedia.org",
            )
        ],
    )


@pytest.mark.asyncio
async def test_summarizer_fallback_without_gemini_key():
    settings = Settings(gemini_api_key="", summary_only=True)
    async with httpx.AsyncClient() as client:
        summarizer = Summarizer(client, settings)
        resp = await summarizer.summarize(_sample_response())

    assert resp.summary is not None
    assert "1631" in resp.summary
    assert resp.summary_image_url == "https://upload.wikimedia.org/taj.jpg"

    items = format_search_response(resp, summary_only=True)
    assert len(items) == 1
    assert items[0]["type"] == "photo"
    assert "<b>Taj Mahal</b>" in items[0]["caption"]
    assert "Source" in items[0]["caption"]


@pytest.mark.asyncio
async def test_summarizer_uses_gemini_api():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == "test-gemini-key"
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": "The Taj Mahal was commissioned in 1631 by Shah Jahan and mostly completed in 1648 in Agra, India."
                                }
                            ]
                        }
                    }
                ]
            },
        )

    settings = Settings(gemini_api_key="test-gemini-key", gemini_model="gemini-3.5-flash-lite", summary_only=True)
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        summarizer = Summarizer(client, settings)
        resp = await summarizer.summarize(_sample_response())

    assert resp.summary == "The Taj Mahal was commissioned in 1631 by Shah Jahan and mostly completed in 1648 in Agra, India."
    items = format_search_response(resp, summary_only=True)
    assert len(items) == 1
    assert items[0]["type"] == "photo"
    assert "Shah Jahan" in items[0]["caption"]


def test_summary_article_without_image_and_non_summary_only():
    resp = _sample_response()
    resp.summary = "Built between 1632 and 1648 in Agra."
    resp.summary_title = "Taj Mahal"
    resp.summary_image_url = None
    resp.summary_source_url = "https://en.wikipedia.org/wiki/Taj_Mahal"

    single = format_search_response(resp, summary_only=True)
    assert len(single) == 1
    assert single[0]["type"] == "article"
    assert "Built between 1632 and 1648" in single[0]["input_message_content"]["message_text"]

    both = format_search_response(resp, summary_only=False)
    assert len(both) == 2
