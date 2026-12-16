import asyncio
import json
from pathlib import Path
from typing import Any

from httpx import AsyncClient, MockTransport, Request, Response
from pytest import MonkeyPatch

from src.scraping.store_scraper import StoreScraper
from src.scraping.stores import STORES
from src.use_cases.products.sync_products import ScrapedProduct


async def read_saved_store(
    monkeypatch: MonkeyPatch, store_name: str, department: dict[str, Any], page_file: str
) -> tuple[list[ScrapedProduct], list[Request]]:
    """The scraper listed in STORES under `store_name`, run over a tree of one department and
    one saved page of that store (real products, as the store gave them)."""
    page = json.loads((Path(__file__).parent / page_file).read_text())
    store: StoreScraper = next(s for s in STORES if s.name == store_name)

    async def no_pause(_: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_pause)
    seen: list[Request] = []

    def answer(request: Request) -> Response:
        seen.append(request)
        if "category/tree" in request.url.path:
            return Response(200, json=[department])
        return Response(206, json=page, headers={"resources": f"0-49/{len(page)}"})

    async with AsyncClient(transport=MockTransport(answer)) as http:
        return [p async for batch in store.scrape(http) for p in batch], seen
