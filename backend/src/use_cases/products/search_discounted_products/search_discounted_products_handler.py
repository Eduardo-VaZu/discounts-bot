from src.persistency.repositories import ProductRepository
from src.use_cases.products.product_contract import ProductContract
from src.use_cases.products.product_mapper import to_product_contract
from src.use_cases.products.search_discounted_products.search_discounted_products_query import (
    SearchDiscountedProductsQuery,
)
from src.use_cases.shared import Handler


class SearchDiscountedProductsHandler(
    Handler[SearchDiscountedProductsQuery, list[ProductContract]]
):
    """The discounted products of a category, biggest percentage off first. A read."""

    def __init__(self, products: ProductRepository) -> None:
        self._products = products

    async def handle(self, message: SearchDiscountedProductsQuery) -> list[ProductContract]:
        found = await self._products.search_discounted(
            message.category, message.limit, message.department
        )
        return [to_product_contract(p) for p in found]
