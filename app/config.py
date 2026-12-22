from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""
    webhook_url: str = ""

    allowed_user_ids: str = ""

    search_provider: Literal["serper", "serpapi", "brave"] = "serper"
    serper_api_key: str = ""
    serpapi_api_key: str = ""
    brave_api_key: str = ""

    max_results: int = 8
    search_country: str = "in"
    search_language: str = "en"
    cache_ttl_seconds: int = 600
    request_timeout_seconds: float = 8.0
    inline_cache_time: int = 300
    inline_debounce_seconds: float = 3.0
    summary_only: bool = True
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    enable_debug_endpoint: bool = False

    port: int = 8080

    @field_validator("max_results")
    @classmethod
    def clamp_max_results(cls, value: int) -> int:
        return max(1, min(value, 20))

    @property
    def allowed_user_id_set(self) -> set[int]:
        if not self.allowed_user_ids.strip():
            return set()
        result: set[int] = set()
        for part in self.allowed_user_ids.split(","):
            part = part.strip()
            if part.isdigit():
                result.add(int(part))
        return result


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
