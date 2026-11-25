"""The suite runs the real app over HTTP against <DB_NAME>_test, migrated once per run."""

import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session", autouse=True)
def test_database() -> Iterator[None]:
    url = os.environ["TEST_DATABASE_URL"]
    if not url.rsplit("/", 1)[-1].endswith("_test"):
        raise RuntimeError("TEST_DATABASE_URL must point at a database whose name ends in _test")
    # Settings are read lazily, so the app built below connects to the test database.
    os.environ["DATABASE_URL"] = url
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    yield


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    from src.main import create_app

    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as c:
        yield c
