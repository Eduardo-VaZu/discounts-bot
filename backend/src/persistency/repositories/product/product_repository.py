from abc import abstractmethod

from src.persistency.models import Product
from src.persistency.repositories.base_repository import BaseRepository


class ProductRepository(BaseRepository[Product]):
    @abstractmethod
    async def find_by_store_and_sku(self, store: str, sku: str) -> Product | None: ...

    @abstractmethod
    async def search(self, text: str, limit: int) -> list[Product]:
        """Products whose name contains the text, ignoring case, cheapest first."""
