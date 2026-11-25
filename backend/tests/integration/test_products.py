"""The products use cases against <DB_NAME>_test: what a scraping round saves and /buscar reads."""

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from sqlmodel import delete
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Product
from src.use_cases.products.dependencies import search_products_handler, sync_products_handler
from src.use_cases.products.search_products import SearchProductsQuery
from src.use_cases.products.sync_products import ScrapedProduct, SyncProductsCommand


def scraped(price: str, name: str = "Televisor 55") -> ScrapedProduct:
    return ScrapedProduct(
        store="tienda", sku=name, name=name, url="https://example.com/p", price=Decimal(price)
    )


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Product))
        await s.commit()
        yield s


async def test_a_new_product_is_saved_with_no_change(session: AsyncSession) -> None:
    changes = await sync_products_handler(session).handle(SyncProductsCommand([scraped("100")]))

    assert changes == []
    assert len(await search_products_handler(session).handle(SearchProductsQuery("televisor"))) == 1


async def test_a_new_price_is_a_change(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    await handler.handle(SyncProductsCommand([scraped("100")]))

    changes = await handler.handle(SyncProductsCommand([scraped("90")]))

    assert [(c.old_price, c.product.price) for c in changes] == [(Decimal(100), Decimal(90))]


async def test_the_same_price_is_no_change(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    await handler.handle(SyncProductsCommand([scraped("100")]))

    assert await handler.handle(SyncProductsCommand([scraped("100.00")])) == []


async def test_search_matches_part_of_the_name_ignoring_case(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand([scraped("100"), scraped("50", name="Lavadora")])
    )

    found = await search_products_handler(session).handle(SearchProductsQuery("LAVA"))

    assert [p.name for p in found] == ["Lavadora"]
