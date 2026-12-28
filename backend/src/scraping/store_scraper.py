from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

from httpx import AsyncClient

from src.use_cases.products.sync_products import ScrapedProduct


@dataclass(frozen=True)
class Reread:
    """What a store answered about skus it was asked for: `found` buyable now, and `gone`, the
    asked skus it did not list or no longer sells. Only skus of a request it answered are here."""

    store: str
    found: list[ScrapedProduct]
    gone: list[str]


class StoreScraper(ABC):
    """One store, or one platform with a parameter: how to read its products now."""

    @property
    @abstractmethod
    def name(self) -> str:
        """The store's short name, saved with each product and listed by /tiendas."""

    @property
    def interval_minutes(self) -> int | None:
        """Minutes between the rounds of this store; None leaves it to SCRAPE_INTERVAL_MINUTES."""
        return None

    @abstractmethod
    def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        """Its products in batches, each one ready to save (a department, a page): an async
        generator, so the round saves a batch before it reads the next and a failure halfway
        keeps what was already read. A batch is never empty and no product comes twice."""

    @abstractmethod
    def scrape_products(self, http: AsyncClient, skus: Sequence[str]) -> AsyncIterator[Reread]:
        """Only these products, by the sku this store saved them with, a `Reread` for each
        request the store answered. A request that fails gives none, so its skus are neither
        found nor gone; nor are those a store leaves for a later round."""
