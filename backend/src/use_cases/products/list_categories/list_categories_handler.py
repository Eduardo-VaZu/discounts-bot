from src.persistency.repositories import ProductRepository
from src.use_cases.products.category_contract import CategoryContract
from src.use_cases.products.list_categories.list_categories_query import ListCategoriesQuery
from src.use_cases.shared import Handler


class ListCategoriesHandler(Handler[ListCategoriesQuery, list[CategoryContract]]):
    """The departments that have offers now, by name. A read: no transaction."""

    def __init__(self, products: ProductRepository) -> None:
        self._products = products

    async def handle(self, message: ListCategoriesQuery) -> list[CategoryContract]:
        counted = await self._products.count_offers_by_department()
        return [CategoryContract(name=name, offers=offers) for name, offers in counted]
