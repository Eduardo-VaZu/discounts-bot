from collections.abc import Awaitable, Callable

from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.repositories.product.product_repository_adapter import (
    ProductRepositoryAdapter,
)
from src.persistency.repositories.sent_offer.sent_offer_repository_adapter import (
    SentOfferRepositoryAdapter,
)
from src.persistency.repositories.subscriber.subscriber_repository_adapter import (
    SubscriberRepositoryAdapter,
)
from src.persistency.repositories.topic.topic_repository_adapter import TopicRepositoryAdapter
from src.persistency.transactions.repositories import Repositories
from src.persistency.transactions.unit_of_work import UnitOfWork


class UnitOfWorkAdapter(UnitOfWork):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def execute[T](self, work: Callable[[Repositories], Awaitable[T]]) -> T:
        repositories = Repositories(
            products=ProductRepositoryAdapter(self._session),
            subscribers=SubscriberRepositoryAdapter(self._session),
            topics=TopicRepositoryAdapter(self._session),
            sent_offers=SentOfferRepositoryAdapter(self._session),
        )
        if self._session.in_transaction():  # a nested execute joins the outer transaction
            return await work(repositories)
        async with self._session.begin():
            return await work(repositories)
