import asyncio
import html
import logging
import re
from typing import Any

from app.cache import TTLCache
from app.config import Settings
from app.models import SearchResponse
from app.search.base import SearchProvider, SearchProviderError
from app.summarizer import Summarizer
from app.telegram.client import TelegramClient
from app.telegram.formatter import format_search_response, make_info_article

logger = logging.getLogger(__name__)

_IMAGE_PREFIX_RE = re.compile(r"^(?:img:|image:|!i\s+)(.+)$", re.IGNORECASE)


def parse_query(raw_query: str) -> tuple[str, str]:
    """Return (mode, cleaned_query) where mode is 'web' or 'image'."""
    query = raw_query.strip()
    match = _IMAGE_PREFIX_RE.match(query)
    if match:
        return "image", match.group(1).strip()
    return "web", query


class UpdateHandler:
    def __init__(
        self,
        settings: Settings,
        search_provider: SearchProvider,
        telegram_client: TelegramClient,
        cache: TTLCache[SearchResponse] | None = None,
        summarizer: Summarizer | None = None,
    ) -> None:
        self.settings = settings
        self.search_provider = search_provider
        self.telegram = telegram_client
        self.cache = cache or TTLCache(ttl_seconds=settings.cache_ttl_seconds)
        self.summarizer = summarizer
        self._query_seq: int = 0
        self._latest_query_by_user: dict[int, int] = {}

    def _is_authorized(self, user_id: int | None) -> bool:
        allowed = self.settings.allowed_user_id_set
        if not allowed:
            return True
        return user_id is not None and user_id in allowed

    def _cache_key(self, mode: str, query: str, limit: int) -> str:
        return f"{self.search_provider.name}:{mode}:{limit}:{query.lower()}"

    async def handle_update(self, update: dict[str, Any]) -> None:
        if "inline_query" in update:
            await self.handle_inline_query(update["inline_query"])
        elif "message" in update:
            await self.handle_message(update["message"])

    async def run_search(self, raw_query: str, limit: int | None = None) -> SearchResponse:
        mode, query = parse_query(raw_query)
        effective_limit = limit or self.settings.max_results
        cache_key = self._cache_key(mode, query, effective_limit)

        cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        if mode == "image":
            response = await self.search_provider.search_images(query, effective_limit)
        else:
            response = await self.search_provider.search_web(query, effective_limit)
            if self.summarizer and (self.settings.summary_only or self.settings.gemini_api_key.strip()):
                response = await self.summarizer.summarize(response)

        self.cache.set(cache_key, response)
        return response

    async def handle_inline_query(self, inline_query: dict[str, Any]) -> None:
        query_id = str(inline_query.get("id") or "")
        raw_query = str(inline_query.get("query") or "")
        user_id = inline_query.get("from", {}).get("id")

        if not query_id:
            return

        if not self._is_authorized(user_id):
            await self.telegram.answer_inline_query(
                query_id,
                [
                    make_info_article(
                        "unauthorized",
                        "Access restricted",
                        "Your Telegram account is not allowed to use this bot.",
                        "Access to this search bot is restricted.",
                    )
                ],
                cache_time=60,
                is_personal=True,
            )
            return

        mode, query = parse_query(raw_query)
        if len(query) < 2:
            await self.telegram.answer_inline_query(
                query_id,
                [
                    make_info_article(
                        "usage",
                        "Type a search query…",
                        "Examples: python asyncio  |  img: mount everest",
                        (
                            "<b>Inline Google Search</b>\n"
                            "Type <code>@bot your query</code> for web results.\n"
                            "Type <code>@bot img: your query</code> for images."
                        ),
                    )
                ],
                cache_time=30,
                is_personal=True,
            )
            return

        debounce = self.settings.inline_debounce_seconds
        cache_key = self._cache_key(mode, query, self.settings.max_results)
        is_cached = self.cache.get(cache_key) is not None

        seq: int | None = None
        if user_id is not None:
            self._query_seq += 1
            seq = self._query_seq
            self._latest_query_by_user[user_id] = seq

        if debounce > 0 and not is_cached:
            await asyncio.sleep(debounce)
            if user_id is not None and self._latest_query_by_user.get(user_id) != seq:
                logger.debug("Skipping superseded inline query %r from user %s", raw_query, user_id)
                return

        try:
            response = await self.run_search(raw_query)
            results = format_search_response(response, summary_only=self.settings.summary_only)
            if not results:
                results = [
                    make_info_article(
                        f"empty_{query}",
                        f"No results for “{query}”",
                        "Try a shorter or different search term.",
                        f"No {html.escape(mode)} results found for <b>{html.escape(query)}</b>.",
                    )
                ]
            await self.telegram.answer_inline_query(
                query_id,
                results,
                cache_time=self.settings.inline_cache_time,
                is_personal=bool(self.settings.allowed_user_id_set),
            )
        except SearchProviderError as exc:
            logger.warning("Search provider error for %r: %s", raw_query, exc)
            await self.telegram.answer_inline_query(
                query_id,
                [
                    make_info_article(
                        "error_provider",
                        "Search temporarily unavailable",
                        str(exc)[:120],
                        f"Search failed: {html.escape(str(exc)[:200])}",
                    )
                ],
                cache_time=5,
                is_personal=True,
            )
        except Exception:
            logger.exception("Unexpected error handling inline query %r", raw_query)
            await self.telegram.answer_inline_query(
                query_id,
                [
                    make_info_article(
                        "error_unexpected",
                        "Something went wrong",
                        "Please try again in a moment.",
                        "Search failed unexpectedly. Please try again.",
                    )
                ],
                cache_time=5,
                is_personal=True,
            )

    async def handle_message(self, message: dict[str, Any]) -> None:
        chat = message.get("chat") or {}
        chat_id = chat.get("id")
        text = str(message.get("text") or "").strip()
        if not chat_id or not text:
            return

        if text.startswith(("/start", "/help")):
            help_text = (
                "<b>Inline Google Search Bot</b>\n\n"
                "Use me in any chat:\n"
                "• <code>@your_bot query</code> — concise web results (+ knowledge card image when available)\n"
                "• <code>@your_bot img: query</code> — image search results\n\n"
                "Make sure inline mode is enabled for this bot in @BotFather (<code>/setinline</code>)."
            )
            await self.telegram.send_message(chat_id, help_text)
