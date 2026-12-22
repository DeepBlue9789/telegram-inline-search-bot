import hmac
import logging
from contextlib import asynccontextmanager
from dataclasses import asdict
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Query, Request

from app.cache import TTLCache
from app.config import get_settings
from app.handler import UpdateHandler
from app.search.base import SearchProviderError, create_search_provider
from app.summarizer import Summarizer
from app.telegram.client import TelegramClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.request_timeout_seconds),
        follow_redirects=True,
    )
    search_provider = create_search_provider(http_client, settings)
    summarizer = Summarizer(http_client, settings)
    telegram_client = TelegramClient(settings.telegram_bot_token, http_client)
    handler = UpdateHandler(
        settings=settings,
        search_provider=search_provider,
        telegram_client=telegram_client,
        cache=TTLCache(ttl_seconds=settings.cache_ttl_seconds),
        summarizer=summarizer,
    )

    app.state.settings = settings
    app.state.http_client = http_client
    app.state.handler = handler
    app.state.telegram = telegram_client
    logger.info("Started Telegram inline search backend (provider=%s)", settings.search_provider)
    try:
        yield
    finally:
        await http_client.aclose()


app = FastAPI(
    title="Telegram Inline Search Bot Backend",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health(request: Request) -> dict[str, Any]:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "provider": settings.search_provider,
        "bot_configured": bool(settings.telegram_bot_token),
    }


@app.post("/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    settings = request.app.state.settings
    if settings.telegram_webhook_secret:
        provided = x_telegram_bot_api_secret_token or ""
        if not hmac.compare_digest(provided, settings.telegram_webhook_secret):
            raise HTTPException(status_code=403, detail="Invalid webhook secret token")

    update = await request.json()
    if not isinstance(update, dict):
        raise HTTPException(status_code=400, detail="Invalid update payload")

    await request.app.state.handler.handle_update(update)
    return {"ok": True}


@app.get("/search")
async def debug_search(
    request: Request,
    q: str = Query(..., min_length=2, description="Search query (prefix with 'img:' for images)"),
    limit: int = Query(default=5, ge=1, le=20),
) -> dict[str, Any]:
    settings = request.app.state.settings
    if not settings.enable_debug_endpoint:
        raise HTTPException(status_code=404, detail="Debug endpoint is disabled")
    try:
        response = await request.app.state.handler.run_search(q, limit=limit)
        return asdict(response)
    except SearchProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
