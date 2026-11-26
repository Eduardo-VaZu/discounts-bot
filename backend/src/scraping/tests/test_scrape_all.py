from decimal import Decimal

from httpx import AsyncClient

from src.scraping.scrape_all import scrape_all
from src.scraping.store_scraper import StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct


class WorkingStore(StoreScraper):
    @property
    def name(self) -> str:
        return "working"

    async def scrape(self, http: AsyncClient) -> list[ScrapedProduct]:
        return [
            ScrapedProduct(
                store=self.name,
                sku="1",
                name="TV",
                url="https://example.com/1",
                category="Tecnologia",
                price=Decimal(10),
                list_price=Decimal(10),
            )
        ]


class BrokenStore(StoreScraper):
    @property
    def name(self) -> str:
        return "broken"

    async def scrape(self, http: AsyncClient) -> list[ScrapedProduct]:
        raise ValueError("the page changed")


async def test_a_store_that_fails_does_not_stop_the_others() -> None:
    async with AsyncClient() as http:
        products = await scrape_all([BrokenStore(), WorkingStore()], http)

    assert [p.store for p in products] == ["working"]
