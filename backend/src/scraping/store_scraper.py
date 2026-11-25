from abc import ABC, abstractmethod

from httpx import AsyncClient

from src.use_cases.products.sync_products import ScrapedProduct


class StoreScraper(ABC):
    """One store, or one platform with a parameter: how to read its products now."""

    @property
    @abstractmethod
    def name(self) -> str:
        """The store's short name, saved with each product and listed by /tiendas."""

    @abstractmethod
    async def scrape(self, http: AsyncClient) -> list[ScrapedProduct]: ...
