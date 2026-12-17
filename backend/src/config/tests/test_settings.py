import pytest
from pydantic import ValidationError

from src.config.settings import Settings


def test_reads_the_database_url_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/app")

    assert Settings().database_url == "postgresql+psycopg://db/app"


def test_fails_without_a_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        Settings()


def test_rejects_an_unknown_log_level(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/app")
    monkeypatch.setenv("LOG_LEVEL", "loud")

    with pytest.raises(ValidationError, match="log_level"):
        Settings()


def test_a_round_has_an_hour_by_default_and_at_least_a_minute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/app")
    assert Settings().scrape_round_limit_minutes == 60

    monkeypatch.setenv("SCRAPE_ROUND_LIMIT_MINUTES", "0")
    with pytest.raises(ValidationError, match="scrape_round_limit_minutes"):
        Settings()
