"""Builds this group's handlers from the ports, given a session."""

from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.dependencies import product_repository, unit_of_work
from src.use_cases.products.list_categories import ListCategoriesHandler
from src.use_cases.products.search_discounted_products import SearchDiscountedProductsHandler
from src.use_cases.products.search_products import SearchProductsHandler
from src.use_cases.products.sync_products import SyncProductsHandler


def sync_products_handler(session: AsyncSession) -> SyncProductsHandler:
    return SyncProductsHandler(unit_of_work(session))


def search_products_handler(session: AsyncSession) -> SearchProductsHandler:
    return SearchProductsHandler(product_repository(session))


def search_discounted_products_handler(session: AsyncSession) -> SearchDiscountedProductsHandler:
    return SearchDiscountedProductsHandler(product_repository(session))


def list_categories_handler(session: AsyncSession) -> ListCategoriesHandler:
    return ListCategoriesHandler(product_repository(session))
