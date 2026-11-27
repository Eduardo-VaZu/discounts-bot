from collections.abc import AsyncIterator
from decimal import Decimal

from httpx import AsyncClient

from src.scraping.scrape_all import scrape_all
from src.scraping.store_scraper import StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct


def tv(sku: str, store: str) -> ScrapedProduct:
    return ScrapedProduct(
        store=store,
        sku=sku,
        name="TV",
        url="https://example.com/1",
        category="Tecnologia",
        price=Decimal(10),
        list_price=Decimal(10),
    )


class WorkingStore(StoreScraper):
    @property
    def name(self) -> str:
        return "working"

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        yield [tv("1", self.name)]
        yield [tv("2", self.name)]


class BrokenStore(StoreScraper):
    @property
    def name(self) -> str:
        return "broken"

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        raise ValueError("the page changed")
        yield []


class HalfwayStore(StoreScraper):
    """Fails after its first department."""

    @property
    def name(self) -> str:
        return "halfway"

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        yield [tv("1", self.name)]
        raise ValueError("the second page changed")


async def test_a_store_that_fails_does_not_stop_the_others() -> None:
    async with AsyncClient() as http:
        batches = [b async for b in scrape_all([BrokenStore(), WorkingStore()], http)]

    assert [[p.sku for p in b] for b in batches] == [["1"], ["2"]]


async def test_what_a_store_gave_before_failing_is_kept() -> None:
    async with AsyncClient() as http:
        batches = [b async for b in scrape_all([HalfwayStore(), WorkingStore()], http)]

    assert [(b[0].store, b[0].sku) for b in batches] == [
        ("halfway", "1"),
        ("working", "1"),
        ("working", "2"),
    ]
