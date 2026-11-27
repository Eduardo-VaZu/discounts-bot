from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from httpx import AsyncClient

from src.use_cases.products.sync_products import ScrapedProduct


class StoreScraper(ABC):
    """One store, or one platform with a parameter: how to read its products now."""

    @property
    @abstractmethod
    def name(self) -> str:
        """The store's short name, saved with each product and listed by /tiendas."""

    @abstractmethod
    def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        """Its products in batches, each one ready to save (a department, a page): an async
        generator, so the round saves a batch before it reads the next and a failure halfway
        keeps what was already read. A batch is never empty and no product comes twice."""
