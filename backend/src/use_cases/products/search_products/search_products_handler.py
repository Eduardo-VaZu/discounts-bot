from src.persistency.repositories import ProductRepository
from src.use_cases.products.product_contract import ProductContract
from src.use_cases.products.product_mapper import to_product_contract
from src.use_cases.products.search_products.search_products_query import SearchProductsQuery
from src.use_cases.shared import Handler


class SearchProductsHandler(Handler[SearchProductsQuery, list[ProductContract]]):
    """The products whose name contains the text, cheapest first. A read: no transaction."""

    def __init__(self, products: ProductRepository) -> None:
        self._products = products

    async def handle(self, message: SearchProductsQuery) -> list[ProductContract]:
        found = await self._products.search(message.text, message.limit)
        return [to_product_contract(p) for p in found]
