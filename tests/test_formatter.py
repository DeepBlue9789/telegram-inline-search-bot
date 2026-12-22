from app.handler import parse_query
from app.models import ImageResult, KnowledgeCard, SearchResponse, SearchResult
from app.telegram.formatter import format_search_response


def test_parse_query_modes():
    assert parse_query("python asyncio") == ("web", "python asyncio")
    assert parse_query("img: sunset goa") == ("image", "sunset goa")
    assert parse_query("IMAGE: Taj Mahal") == ("image", "Taj Mahal")
    assert parse_query("!i golden retriever") == ("image", "golden retriever")


def test_format_web_with_knowledge_card_image():
    response = SearchResponse(
        query="taj mahal",
        provider="serper",
        mode="web",
        knowledge=KnowledgeCard(
            title="Taj Mahal",
            subtitle="Mausoleum in Agra, India",
            description="An ivory-white marble mausoleum on the right bank of the river Yamuna.",
            url="https://en.wikipedia.org/wiki/Taj_Mahal",
            image_url="https://upload.wikimedia.org/example/taj.jpg",
        ),
        results=[
            SearchResult(
                title="Taj Mahal — Official Site & <Tickets>",
                url="https://www.tajmahal.gov.in/",
                snippet="Plan your visit with timing & entry details.",
                display_link="tajmahal.gov.in",
                image_url="https://www.tajmahal.gov.in/thumb.jpg",
            )
        ],
    )

    items = format_search_response(response)
    assert len(items) == 2
    assert items[0]["type"] == "photo"
    assert items[0]["photo_url"] == "https://upload.wikimedia.org/example/taj.jpg"
    assert "<b>Taj Mahal</b>" in items[0]["caption"]
    assert items[1]["type"] == "article"
    # HTML must be escaped so Telegram accepts the message
    assert "&lt;Tickets&gt;" in items[1]["input_message_content"]["message_text"]
    assert "&amp;" in items[1]["input_message_content"]["message_text"]
    assert items[1]["thumbnail_url"] == "https://www.tajmahal.gov.in/thumb.jpg"


def test_format_image_mode_results():
    response = SearchResponse(
        query="red panda",
        provider="serper",
        mode="image",
        images=[
            ImageResult(
                title="Red panda on branch",
                image_url="https://example.com/panda.jpg",
                thumbnail_url="https://example.com/panda_thumb.jpg",
                source_url="https://example.com/page",
                source_name="Example",
                width=1200,
                height=800,
            ),
            ImageResult(
                title="Invalid non-http",
                image_url="data:image/png;base64,abc",
            ),
        ],
    )

    items = format_search_response(response)
    assert len(items) == 1
    assert items[0]["type"] == "photo"
    assert items[0]["photo_width"] == 1200
    assert 'href="https://example.com/page"' in items[0]["caption"]
    assert len(items[0]["id"]) <= 64
