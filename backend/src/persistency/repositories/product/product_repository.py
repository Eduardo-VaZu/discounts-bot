from abc import abstractmethod

from src.persistency.models import Product
from src.persistency.repositories.base_repository import BaseRepository


class ProductRepository(BaseRepository[Product]):
    @abstractmethod
    async def find_by_store_and_sku(self, store: str, sku: str) -> Product | None: ...

    @abstractmethod
    async def search(self, text: str, limit: int) -> list[Product]:
        """Products whose name contains the text, ignoring case, cheapest first."""

    @abstractmethod
    async def search_discounted(self, category: str, limit: int) -> list[Product]:
        """Products below their regular price whose category path contains the text, ignoring
        case, biggest percentage off first."""

    @abstractmethod
    async def count_offers_by_department(self) -> list[tuple[str, int]]:
        """Each department (the first part of the category path) with its discounted products,
        by name. A department with no offer is not listed."""
