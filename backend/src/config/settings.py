"""The environment, validated once. Compose passes every variable: nothing reads a .env file."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # validate_default makes a missing DATABASE_URL fail here, at startup, with its name.
    model_config = SettingsConfigDict(env_file=None, extra="ignore", validate_default=True)

    database_url: Annotated[str, Field(min_length=1)] = ""
    log_level: Literal["debug", "info", "warning", "error"] = "info"

    # The worker's. An empty token is valid: the worker scrapes and logs, with no bot.
    telegram_bot_token: str = ""
    telegram_chat_ids: list[int] = Field(default_factory=list[int])
    scrape_interval_minutes: Annotated[int, Field(ge=1)] = 60
    # A round that takes longer is cancelled, so a stuck request cannot stop the worker.
    scrape_round_limit_minutes: Annotated[int, Field(ge=1)] = 60
    browser_ws_endpoint: str = "ws://browser:3000/"


@lru_cache
def get_settings() -> Settings:
    return Settings()
