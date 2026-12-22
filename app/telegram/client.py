import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class TelegramAPIError(RuntimeError):
    """Raised when Telegram Bot API returns an error."""


class TelegramClient:
    """Minimal async wrapper around the Telegram Bot API."""

    def __init__(self, bot_token: str, client: httpx.AsyncClient) -> None:
        self.bot_token = bot_token
        self.client = client
        self.base_url = f"https://api.telegram.org/bot{bot_token}"

    async def call(self, method: str, payload: dict[str, Any] | None = None, timeout: float | None = None) -> Any:
        if not self.bot_token:
            raise TelegramAPIError("TELEGRAM_BOT_TOKEN is not configured.")
        url = f"{self.base_url}/{method}"
        kwargs: dict[str, Any] = {"json": payload or {}}
        if timeout is not None:
            kwargs["timeout"] = timeout
        resp = await self.client.post(url, **kwargs)
        data = resp.json()
        if resp.status_code >= 400 or not data.get("ok"):
            desc = data.get("description", resp.text[:200])
            raise TelegramAPIError(f"Telegram {method} failed ({resp.status_code}): {desc}")
        return data.get("result")

    async def answer_inline_query(
        self,
        inline_query_id: str,
        results: list[dict[str, Any]],
        cache_time: int = 300,
        is_personal: bool = False,
        next_offset: str = "",
    ) -> bool:
        payload: dict[str, Any] = {
            "inline_query_id": inline_query_id,
            "results": results[:50],
            "cache_time": cache_time,
            "is_personal": is_personal,
        }
        if next_offset:
            payload["next_offset"] = next_offset
        return bool(await self.call("answerInlineQuery", payload))

    async def send_message(
        self,
        chat_id: int,
        text: str,
        parse_mode: str = "HTML",
        disable_preview: bool = True,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": parse_mode,
            "link_preview_options": {"is_disabled": disable_preview},
        }
        return await self.call("sendMessage", payload)

    async def set_webhook(self, url: str, secret_token: str = "") -> bool:
        payload: dict[str, Any] = {
            "url": url,
            "allowed_updates": ["inline_query", "message"],
        }
        if secret_token:
            payload["secret_token"] = secret_token
        return bool(await self.call("setWebhook", payload))

    async def delete_webhook(self, drop_pending_updates: bool = False) -> bool:
        return bool(await self.call("deleteWebhook", {"drop_pending_updates": drop_pending_updates}))

    async def get_updates(
        self,
        offset: int | None = None,
        timeout: int = 25,
    ) -> list[dict[str, Any]]:
        payload: dict[str, Any] = {
            "timeout": timeout,
            "allowed_updates": ["inline_query", "message"],
        }
        if offset is not None:
            payload["offset"] = offset
        result = await self.call("getUpdates", payload, timeout=timeout + 10)
        return result if isinstance(result, list) else []

    async def get_me(self) -> dict[str, Any]:
        return await self.call("getMe")
