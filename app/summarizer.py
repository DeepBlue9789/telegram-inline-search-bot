import logging
from typing import Any

import httpx

from app.config import Settings
from app.models import SearchResponse

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are a concise reference assistant inside a chat app. "
    "Using the search context provided, answer the user's query directly in 2 to 4 short sentences "
    "(maximum ~70 words). Focus on the exact information asked. "
    "Use plain text only (no markdown, no bullet lists, no headings, no intro filler). "
    "If the context is slightly outdated or missing a specific detail, answer accurately with what you know."
)


def _pick_image_and_source(response: SearchResponse) -> tuple[str | None, str | None, str]:
    """Select the best thumbnail image URL, source URL, and display title."""
    title = response.query.strip()
    image_url: str | None = None
    source_url: str | None = None

    if response.knowledge:
        title = response.knowledge.title or title
        image_url = response.knowledge.image_url
        source_url = response.knowledge.url

    for res in response.results:
        if not image_url and res.image_url:
            image_url = res.image_url
        if not source_url and res.url:
            source_url = res.url
        if image_url and source_url:
            break

    return image_url, source_url, title


def _build_context(response: SearchResponse) -> str:
    lines: list[str] = []
    if response.knowledge:
        kg = response.knowledge
        header = kg.title + (f" ({kg.subtitle})" if kg.subtitle else "")
        lines.append(f"Quick fact: {header}")
        if kg.description:
            lines.append(kg.description)
    for i, res in enumerate(response.results[:5], start=1):
        snippet = f" — {res.snippet}" if res.snippet else ""
        date = f" [{res.date}]" if res.date else ""
        lines.append(f"{i}. {res.title}{date}{snippet}")
    return "\n".join(lines).strip()


def _fallback_summary(response: SearchResponse) -> str | None:
    """Create a concise non-AI summary from Google's Knowledge Graph or top snippet."""
    if response.knowledge and response.knowledge.description:
        prefix = f"{response.knowledge.subtitle}. " if response.knowledge.subtitle else ""
        return f"{prefix}{response.knowledge.description}".strip()
    if response.results and response.results[0].snippet:
        return response.results[0].snippet.strip()
    return None


class Summarizer:
    """Produces a short AI summary grounded in search results (with non-AI fallback)."""

    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings

    async def summarize(self, response: SearchResponse) -> SearchResponse:
        if response.mode == "image":
            return response

        image_url, source_url, title = _pick_image_and_source(response)
        summary_text: str | None = None

        api_key = self.settings.gemini_api_key.strip()
        if api_key:
            summary_text = await self._call_gemini(response, api_key)
        else:
            logger.info("GEMINI_API_KEY not set; using concise Knowledge Graph / top snippet summary.")

        if not summary_text:
            summary_text = _fallback_summary(response)

        if summary_text:
            response.summary = summary_text
            response.summary_title = title
            response.summary_image_url = image_url
            response.summary_source_url = source_url

        return response

    async def _call_gemini(self, response: SearchResponse, api_key: str) -> str | None:
        model = self.settings.gemini_model.strip() or "gemini-3.5-flash-lite"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        context = _build_context(response)
        user_prompt = f"Query: {response.query}\n\nSearch context:\n{context or '(none)'}"

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 180,
            },
        }
        try:
            resp = await self.client.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
            )
            if resp.status_code >= 400:
                logger.warning("Gemini API error (%s): %s", resp.status_code, resp.text[:200])
                return None
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts") or []
            text = " ".join(p.get("text", "").strip() for p in parts if isinstance(p, dict) and p.get("text")).strip()
            return text or None
        except Exception as exc:
            logger.warning("Gemini summarization failed: %s", exc)
            return None
