import hashlib
import html
import re
from typing import Any

from app.models import ImageResult, KnowledgeCard, SearchResponse, SearchResult

_WHITESPACE_RE = re.compile(r"\s+")


def _clean_text(text: str, max_len: int) -> str:
    compact = _WHITESPACE_RE.sub(" ", text).strip()
    if len(compact) <= max_len:
        return compact
    truncated = compact[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,.;:")
    return (truncated or compact[: max_len - 1]) + "…"


def _result_id(prefix: str, value: str, index: int) -> str:
    digest = hashlib.sha1(f"{prefix}:{index}:{value}".encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{digest}"


def _is_direct_image_url(url: str | None) -> bool:
    """Heuristically check if a URL is likely a valid HTTPS image for Telegram photo results."""
    if not url or not url.startswith("https://"):
        return False
    lower = url.lower()
    if any(bad in lower for bad in (".svg", "data:image", "favicon")):
        return False
    return True


def _format_knowledge_caption(card: KnowledgeCard) -> str:
    parts: list[str] = [f"<b>{html.escape(_clean_text(card.title, 120))}</b>"]
    if card.subtitle:
        parts.append(f"<i>{html.escape(_clean_text(card.subtitle, 80))}</i>")
    if card.description:
        parts.append("")
        parts.append(html.escape(_clean_text(card.description, 450)))
    if card.url:
        parts.append("")
        parts.append(f'<a href="{html.escape(card.url, quote=True)}">More info</a>')
    return "\n".join(parts)[:1024]


def _format_web_message(result: SearchResult) -> str:
    title = html.escape(_clean_text(result.title, 160))
    url = html.escape(result.url, quote=True)
    lines = [f'<b><a href="{url}">{title}</a></b>']

    if result.snippet:
        lines.append(html.escape(_clean_text(result.snippet, 280)))

    meta_parts = []
    if result.display_link:
        meta_parts.append(html.escape(result.display_link))
    if result.date:
        meta_parts.append(html.escape(result.date))
    if meta_parts:
        lines.append(f"<i>{' · '.join(meta_parts)}</i>")

    return "\n".join(lines)


def _format_image_caption(img: ImageResult) -> str:
    title = html.escape(_clean_text(img.title, 120))
    if img.source_url:
        source_label = html.escape(_clean_text(img.source_name or "Source", 60))
        url = html.escape(img.source_url, quote=True)
        return f'<b>{title}</b>\n<a href="{url}">{source_label}</a>'[:1024]
    if img.source_name:
        return f"<b>{title}</b>\n<i>{html.escape(_clean_text(img.source_name, 60))}</i>"[:1024]
    return f"<b>{title}</b>"[:1024]


def _format_summary_text(title: str, summary: str, source_url: str | None) -> str:
    parts = [f"<b>{html.escape(_clean_text(title, 120))}</b>", "", html.escape(_clean_text(summary, 700))]
    if source_url:
        parts.append("")
        parts.append(f'<a href="{html.escape(source_url, quote=True)}">Source</a>')
    return "\n".join(parts)[:1024]


def _make_summary_result(response: SearchResponse) -> dict[str, Any]:
    title = response.summary_title or response.query
    summary = response.summary or ""
    image_url = response.summary_image_url
    source_url = response.summary_source_url
    text = _format_summary_text(title, summary, source_url)

    if _is_direct_image_url(image_url):
        return {
            "type": "photo",
            "id": _result_id("sumimg", response.query, 0),
            "photo_url": image_url,
            "thumbnail_url": image_url,
            "title": _clean_text(title, 80),
            "description": _clean_text(summary, 140),
            "caption": text,
            "parse_mode": "HTML",
        }

    article: dict[str, Any] = {
        "type": "article",
        "id": _result_id("sum", response.query, 0),
        "title": _clean_text(title, 80),
        "description": _clean_text(summary, 140),
        "input_message_content": {
            "message_text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        },
    }
    if source_url:
        article["url"] = source_url
    return article


def format_search_response(response: SearchResponse, summary_only: bool = False) -> list[dict[str, Any]]:
    """Convert a SearchResponse into concise Telegram InlineQueryResult objects."""
    if response.mode == "image":
        return _format_image_results(response.images)

    if response.summary:
        summary_item = _make_summary_result(response)
        if summary_only:
            return [summary_item]
        inline_results: list[dict[str, Any]] = [summary_item]
    else:
        inline_results = []

    if response.knowledge and not response.summary and (response.knowledge.description or response.knowledge.image_url):
        card = response.knowledge
        caption = _format_knowledge_caption(card)
        if _is_direct_image_url(card.image_url):
            # Include a visual card as the top result when an image is available
            inline_results.append(
                {
                    "type": "photo",
                    "id": _result_id("kgimg", card.title, 0),
                    "photo_url": card.image_url,
                    "thumbnail_url": card.image_url,
                    "title": _clean_text(card.title, 80),
                    "description": _clean_text(card.description or card.subtitle or "Quick answer", 120),
                    "caption": caption,
                    "parse_mode": "HTML",
                }
            )
        else:
            item: dict[str, Any] = {
                "type": "article",
                "id": _result_id("kg", card.title, 0),
                "title": _clean_text(card.title, 80),
                "description": _clean_text(card.description or card.subtitle or "Quick answer", 120),
                "input_message_content": {
                    "message_text": caption,
                    "parse_mode": "HTML",
                    "link_preview_options": {
                        "is_disabled": not bool(card.url),
                        "prefer_small_media": True,
                    },
                },
            }
            if card.url:
                item["url"] = card.url
            inline_results.append(item)

    for idx, res in enumerate(response.results, start=1):
        message_text = _format_web_message(res)
        desc_parts = []
        if res.display_link:
            desc_parts.append(res.display_link)
        if res.snippet:
            desc_parts.append(_clean_text(res.snippet, 100))

        article: dict[str, Any] = {
            "type": "article",
            "id": _result_id("web", res.url, idx),
            "title": _clean_text(res.title, 80),
            "description": _clean_text(" — ".join(desc_parts) if desc_parts else res.url, 140),
            "url": res.url,
            "input_message_content": {
                "message_text": message_text,
                "parse_mode": "HTML",
                "link_preview_options": {
                    "is_disabled": False,
                    "prefer_small_media": True,
                    "url": res.url,
                },
            },
        }
        if res.image_url and res.image_url.startswith("https://"):
            article["thumbnail_url"] = res.image_url
        inline_results.append(article)

    return inline_results[:50]


def _format_image_results(images: list[ImageResult]) -> list[dict[str, Any]]:
    inline_results: list[dict[str, Any]] = []
    for idx, img in enumerate(images, start=1):
        if not img.image_url.startswith(("https://", "http://")):
            continue
        thumb = img.thumbnail_url or img.image_url
        photo: dict[str, Any] = {
            "type": "photo",
            "id": _result_id("img", img.image_url, idx),
            "photo_url": img.image_url,
            "thumbnail_url": thumb,
            "title": _clean_text(img.title, 80),
            "caption": _format_image_caption(img),
            "parse_mode": "HTML",
        }
        if img.width and img.height:
            photo["photo_width"] = img.width
            photo["photo_height"] = img.height
        inline_results.append(photo)
    return inline_results[:50]


def make_info_article(article_id: str, title: str, description: str, message_text: str) -> dict[str, Any]:
    return {
        "type": "article",
        "id": _result_id("info", article_id, 0),
        "title": _clean_text(title, 80),
        "description": _clean_text(description, 140),
        "input_message_content": {
            "message_text": message_text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        },
    }
