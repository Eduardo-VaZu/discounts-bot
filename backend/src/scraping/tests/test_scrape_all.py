from collections.abc import AsyncIterator, Sequence
from decimal import Decimal

from httpx import AsyncClient

from src.scraping.scrape_all import scrape_all, scrape_products_all
from src.scraping.store_scraper import Reread, StoreScraper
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


asked: list[tuple[str, list[str]]] = []


class WorkingStore(StoreScraper):
    @property
    def name(self) -> str:
        return "working"

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        yield [tv("1", self.name)]
        yield [tv("2", self.name)]

    async def scrape_products(
        self, http: AsyncClient, skus: Sequence[str]
    ) -> AsyncIterator[Reread]:
        asked.append((self.name, list(skus)))
        yield Reread(self.name, [tv(sku, self.name) for sku in skus], [])


class BrokenStore(StoreScraper):
    @property
    def name(self) -> str:
        return "broken"

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        raise ValueError("the page changed")
        yield []

    async def scrape_products(
        self, http: AsyncClient, skus: Sequence[str]
    ) -> AsyncIterator[Reread]:
        raise ValueError("the page changed")
        yield Reread(self.name, [], [])


class HalfwayStore(StoreScraper):
    """Fails after its first department."""

    @property
    def name(self) -> str:
        return "halfway"

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        yield [tv("1", self.name)]
        raise ValueError("the second page changed")

    async def scrape_products(
        self, http: AsyncClient, skus: Sequence[str]
    ) -> AsyncIterator[Reread]:
        yield Reread(self.name, [tv(skus[0], self.name)], [])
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


async def test_a_store_that_fails_while_reread_does_not_stop_the_others() -> None:
    asked.clear()
    async with AsyncClient() as http:
        batches = [
            b
            async for b in scrape_products_all(
                [BrokenStore(), HalfwayStore(), WorkingStore()],
                http,
                {"broken": ["1"], "halfway": ["7", "8"], "working": ["3"]},
            )
        ]

    assert [[(p.store, p.sku) for p in b.found] for b in batches] == [
        [("halfway", "7")],
        [("working", "3")],
    ]


async def test_a_store_with_no_skus_is_not_asked() -> None:
    asked.clear()
    async with AsyncClient() as http:
        batches = [b async for b in scrape_products_all([WorkingStore()], http, {"other": ["1"]})]

    assert batches == []
    assert asked == []
