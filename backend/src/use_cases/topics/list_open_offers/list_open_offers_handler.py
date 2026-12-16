from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.list_open_offers.list_open_offers_query import ListOpenOffersQuery


class ListOpenOffersHandler(Handler[ListOpenOffersQuery, dict[str, list[str]]]):
    """The skus, by store, of the published offers that can still end: the products a round
    reads again to see whether their price went back up. A read: it records nothing."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: ListOpenOffersQuery) -> dict[str, list[str]]:
        async def work(repositories: Repositories) -> dict[str, list[str]]:
            return await repositories.sent_offers.find_open_skus(message.window)

        return await self._unit_of_work.execute(work)
