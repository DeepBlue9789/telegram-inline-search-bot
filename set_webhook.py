"""Helper script to register your deployed webhook URL with Telegram."""

import asyncio
import sys

import httpx

from app.config import get_settings
from app.telegram.client import TelegramClient


async def main() -> None:
    settings = get_settings()
    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is missing in .env")

    webhook_url = sys.argv[1] if len(sys.argv) > 1 else settings.webhook_url
    if not webhook_url.startswith("https://"):
        raise SystemExit("Usage: python set_webhook.py https://your-domain/webhook")

    async with httpx.AsyncClient(timeout=10.0) as client:
        tg = TelegramClient(settings.telegram_bot_token, client)
        ok = await tg.set_webhook(webhook_url, secret_token=settings.telegram_webhook_secret)
        me = await tg.get_me()
        print(f"Webhook set={ok} for @{me.get('username')} -> {webhook_url}")
        if not me.get("supports_inline_queries"):
            print("WARNING: Enable inline mode in @BotFather with /setinline!")


if __name__ == "__main__":
    asyncio.run(main())
