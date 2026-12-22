"""Run the bot locally using Telegram long polling (no public HTTPS URL required)."""

import asyncio
import logging

import httpx

from app.cache import TTLCache
from app.config import get_settings
from app.handler import UpdateHandler
from app.search.base import create_search_provider
from app.summarizer import Summarizer
from app.telegram.client import TelegramAPIError, TelegramClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is required in .env to run polling mode.")

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(settings.request_timeout_seconds),
        follow_redirects=True,
    ) as client:
        telegram = TelegramClient(settings.telegram_bot_token, client)
        search_provider = create_search_provider(client, settings)
        summarizer = Summarizer(client, settings)
        handler = UpdateHandler(
            settings=settings,
            search_provider=search_provider,
            telegram_client=telegram,
            cache=TTLCache(ttl_seconds=settings.cache_ttl_seconds),
            summarizer=summarizer,
        )

        # Ensure webhook is cleared before long polling
        await telegram.delete_webhook(drop_pending_updates=False)
        me = await telegram.get_me()
        logger.info(
            "Polling as @%s (provider=%s, inline_enabled=%s)",
            me.get("username"),
            settings.search_provider,
            me.get("supports_inline_queries"),
        )
        if not me.get("supports_inline_queries"):
            logger.warning(
                "Inline mode is DISABLED on this bot! Open @BotFather -> /setinline to enable it."
            )

        offset: int | None = None
        while True:
            try:
                updates = await telegram.get_updates(offset=offset, timeout=25)
                for update in updates:
                    offset = update["update_id"] + 1
                    asyncio.create_task(handler.handle_update(update))
            except TelegramAPIError as exc:
                logger.error("Telegram API error during polling: %s", exc)
                await asyncio.sleep(3)
            except Exception:
                logger.exception("Unexpected polling error")
                await asyncio.sleep(3)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopped polling.")
