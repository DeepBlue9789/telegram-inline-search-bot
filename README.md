# Telegram Inline Google Search Bot Backend

A lightweight FastAPI backend for a Telegram bot that lets you search Google inline while chatting with anyone and send concise results (with images/thumbnails when available).

## Features

- **Inline web search:** Type `@your_bot query` in any chat for concise results with link previews and domain labels.
- **Knowledge card with image:** When Google returns a Knowledge Graph or Answer Box with an image, it appears as a clean visual card at the top.
- **Inline image search:** Prefix with `img:` (or `image:` / `!i `) — e.g. `@your_bot img: sunset goa` — to return image results with concise source captions.
- **Pluggable search providers:**
  - `serper` (**default / recommended**): Google Search + Knowledge Graph + Images via [Serper.dev](https://serper.dev)
  - `serpapi`: Google Search + Images via [SerpApi](https://serpapi.com)
  - `brave`: Web + Images via [Brave Search API](https://brave.com/search/api/)
  > **Note:** Google's Custom Search JSON API is closed to new customers and is being discontinued on January 1, 2027, so this backend uses active JSON search APIs instead.
- **Fast & quota-friendly:** Bounded in-memory TTL cache (`CACHE_TTL_SECONDS`) + Telegram inline caching (`INLINE_CACHE_TIME`).
- **Both run modes:**
  - **Long polling** (`run_polling.py`) for instant local testing with no HTTPS/domain needed.
  - **Webhook server** (`app/main.py`) with `X-Telegram-Bot-Api-Secret-Token` verification for production hosting.
- **Optional access control:** Restrict usage to specific Telegram user IDs via `ALLOWED_USER_IDS`.

## Quick Setup

### 1. Create your Telegram bot & enable inline mode

1. Open [@BotFather](https://t.me/BotFather) in Telegram and run `/newbot`.
2. Copy the bot token.
3. Run `/setinline` in `@BotFather`, select your bot, and set a placeholder such as `Search Google...`.
   - Inline mode **must** be enabled for `@your_bot query` to work in chats.

### 2. Get a Search API key

Pick one provider (default is `serper`):
- **Serper.dev** (Google Search): create an account at [serper.dev](https://serper.dev) and copy your API key into `SERPER_API_KEY`.
- Or set `SEARCH_PROVIDER=serpapi` + `SERPAPI_API_KEY`, or `SEARCH_PROVIDER=brave` + `BRAVE_API_KEY`.

### 3. Configure environment

```bash
cp .env.example .env
# Edit .env with TELEGRAM_BOT_TOKEN and your search API key
```

### 4. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running Locally (Polling Mode)

Best for trying it out immediately on your machine without setting up HTTPS or ngrok:

```bash
python run_polling.py
```

Open any Telegram chat, type `@your_bot_username taj mahal`, and tap a result to send it!

## Running in Production (Webhook Mode)

1. Deploy this folder (using the included `Dockerfile` or `uvicorn app.main:app --host 0.0.0.0 --port 8080`) to any HTTPS host (Cloud Run, Render, Railway, Fly.io, etc.).
2. Set your environment variables (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`, `SERPER_API_KEY`, etc.).
3. Register the webhook with Telegram:

```bash
python set_webhook.py https://your-deployed-url.com/webhook
```

4. Check health: `GET https://your-deployed-url.com/health`

## Running on Raspberry Pi (CasaOS / Docker Compose)

This is the easiest setup if your Pi runs **CasaOS**. It uses long polling so no ports, HTTPS, or Tailscale are needed.

```bash
git clone <your-repo-url>
cd telegram-inline-search-bot
cp .env.example .env && nano .env   # add TELEGRAM_BOT_TOKEN and SERPER_API_KEY
docker compose up -d --build
```

It will automatically show up in your CasaOS container list (`telegram-search-bot`). To update later:

```bash
git pull && docker compose up -d --build
```

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health check and active provider status |
| `POST` | `/webhook` | Telegram webhook receiver (verifies `X-Telegram-Bot-Api-Secret-Token` if configured) |
| `GET` | `/search?q=...` | Optional debug endpoint (enabled only when `ENABLE_DEBUG_ENDPOINT=true`) |

## Running Tests

```bash
pytest -v
```
