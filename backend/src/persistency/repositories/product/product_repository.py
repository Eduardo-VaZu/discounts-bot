from abc import abstractmethod
from collections.abc import Sequence
from decimal import Decimal

from src.persistency.models import Product
from src.persistency.repositories.base_repository import BaseRepository


class ProductRepository(BaseRepository[Product]):
    @abstractmethod
    async def find_by_store_and_skus(self, store: str, skus: Sequence[str]) -> list[Product]:
        """The saved products of a store with any of these skus, in one query."""

    @abstractmethod
    async def search(self, text: str, limit: int) -> list[Product]:
        """Products whose name contains the text, ignoring case, cheapest first."""

    @abstractmethod
    async def search_discounted(
        self, category: str, limit: int, department: bool = False
    ) -> list[Product]:
        """Products below their regular price whose category path contains the text, ignoring
        case, biggest percentage off first."""

    @abstractmethod
    async def find_discounted_between(
        self,
        min_percent: int,
        max_percent: int,
        words: Sequence[str],
        limit: int,
        above_price: Decimal = Decimal(0),
        max_price: Decimal | None = None,
    ) -> list[Product]:
        """The biggest discounts first, among the products with a category whose discount is
        within a point of the range, whose price is over `above_price` and up to `max_price`, and
        whose category holds any of the words (any when there are none), read as the topics do: no
        accents, and "word/" is a whole department. A point of margin: SQL and Python round a half
        differently, so the caller rounds and decides the edges."""

    @abstractmethod
    async def count_offers_by_department(self) -> list[tuple[str, int]]:
        """Each department (the first part of the category path) with its discounted products,
        by name. A department with no offer is not listed."""
