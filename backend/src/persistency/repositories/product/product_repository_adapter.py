from collections.abc import Sequence

from sqlalchemy import ColumnElement, or_
from sqlmodel import col, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.models import Product
from src.persistency.repositories.base_repository_adapter import BaseRepositoryAdapter
from src.persistency.repositories.product.product_repository import ProductRepository


class ProductRepositoryAdapter(BaseRepositoryAdapter[Product], ProductRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Product)

    async def find_by_store_and_skus(self, store: str, skus: Sequence[str]) -> list[Product]:
        statement = select(Product).where(Product.store == store, col(Product.sku).in_(skus))
        return list((await self._session.exec(statement)).all())

    async def search(self, text: str, limit: int) -> list[Product]:
        statement = (
            select(Product)
            .where(col(Product.name).icontains(text))
            .order_by(col(Product.price))
            .limit(limit)
        )
        return list((await self._session.exec(statement)).all())

    async def search_discounted(self, category: str, limit: int) -> list[Product]:
        percentage_off = (col(Product.list_price) - col(Product.price)) / col(Product.list_price)
        statement = (
            select(Product)
            .where(
                col(Product.category).icontains(category),
                col(Product.list_price) > col(Product.price),
            )
            .order_by(percentage_off.desc())
            .limit(limit)
        )
        return list((await self._session.exec(statement)).all())

    async def find_discounted_between(
        self, min_percent: int, max_percent: int, words: Sequence[str], limit: int
    ) -> list[Product]:
        percentage = (col(Product.list_price) - col(Product.price)) / col(Product.list_price) * 100
        conditions: list[ColumnElement[bool]] = [
            col(Product.category) != "",
            col(Product.list_price) > col(Product.price),
            percentage >= min_percent - 1,
            percentage <= max_percent + 1,
        ]
        if words:
            conditions.append(
                or_(*(col(Product.category).icontains(w, autoescape=True) for w in words))
            )
        statement = select(Product).where(*conditions).order_by(percentage.desc()).limit(limit)
        return list((await self._session.exec(statement)).all())

    async def count_offers_by_department(self) -> list[tuple[str, int]]:
        department = func.split_part(col(Product.category), "/", 1)
        statement = (
            select(department, func.count())
            .where(col(Product.list_price) > col(Product.price), col(Product.category) != "")
            .group_by(department)
            .order_by(department)
        )
        return [(name, count) for name, count in (await self._session.exec(statement)).all()]
