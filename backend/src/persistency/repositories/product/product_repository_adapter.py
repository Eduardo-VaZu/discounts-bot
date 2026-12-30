from collections.abc import Sequence
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, or_
from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.models import Product
from src.persistency.repositories.base_repository_adapter import BaseRepositoryAdapter
from src.persistency.repositories.clock import since
from src.persistency.repositories.product.product_repository import ProductRepository
from src.shared import ACCENTED, PLAIN, fold

# A product no round has read for this long may show a price that is no longer true, so no query
# that offers products returns it; a round that reads it again brings it back.
FRESH_FOR = timedelta(days=7)


def fresh() -> ColumnElement[bool]:
    return col(Product.updated_at) >= since(FRESH_FOR)


def category_has(word: str) -> ColumnElement[bool]:
    """The words of a topic as its matcher reads them: no accents, and one that ends in a slash is
    a whole department."""
    category = func.translate(func.lower(col(Product.category)), ACCENTED, PLAIN)
    if word.endswith("/"):
        return func.concat(category, "/").startswith(fold(word), autoescape=True)
    return category.contains(fold(word), autoescape=True)


class ProductRepositoryAdapter(BaseRepositoryAdapter[Product], ProductRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Product)

    async def find_by_store_and_skus(self, store: str, skus: Sequence[str]) -> list[Product]:
        statement = select(Product).where(Product.store == store, col(Product.sku).in_(skus))
        return list((await self._session.exec(statement)).all())

    async def search(self, text: str, limit: int) -> list[Product]:
        statement = (
            select(Product)
            .where(col(Product.name).icontains(text, autoescape=True), fresh())
            .order_by(col(Product.price))
            .limit(limit)
        )
        return list((await self._session.exec(statement)).all())

    async def search_discounted(
        self, category: str, limit: int, department: bool = False
    ) -> list[Product]:
        percentage_off = (col(Product.list_price) - col(Product.price)) / col(Product.list_price)
        # A department is the first part of the path, as /categorias counts it; any other text is
        # looked for anywhere in the path.
        matches = (
            func.lower(func.split_part(col(Product.category), "/", 1)) == category.lower()
            if department
            else col(Product.category).icontains(category, autoescape=True)
        )
        statement = (
            select(Product)
            .where(
                matches,
                col(Product.list_price) > col(Product.price),
                fresh(),
            )
            .order_by(percentage_off.desc())
            .limit(limit)
        )
        return list((await self._session.exec(statement)).all())

    async def find_discounted_between(
        self,
        min_percent: int,
        max_percent: int,
        words: Sequence[str],
        limit: int,
        above_price: Decimal = Decimal(0),
        max_price: Decimal | None = None,
    ) -> list[Product]:
        percentage = (col(Product.list_price) - col(Product.price)) / col(Product.list_price) * 100
        conditions: list[ColumnElement[bool]] = [
            col(Product.category) != "",
            col(Product.list_price) > col(Product.price),
            fresh(),
            percentage >= min_percent - 1,
            percentage <= max_percent + 1,
            col(Product.price) > above_price,
        ]
        if max_price is not None:
            conditions.append(col(Product.price) <= max_price)
        if words:
            conditions.append(or_(*(category_has(w) for w in words)))
        statement = select(Product).where(*conditions).order_by(percentage.desc()).limit(limit)
        return list((await self._session.exec(statement)).all())

    async def count_offers_by_department(self) -> list[tuple[str, int]]:
        department = func.split_part(col(Product.category), "/", 1)
        statement = (
            select(department, func.count())
            .where(
                col(Product.list_price) > col(Product.price),
                col(Product.category) != "",
                fresh(),
            )
            .group_by(department)
            .order_by(department)
        )
        return [(name, count) for name, count in (await self._session.exec(statement)).all()]
