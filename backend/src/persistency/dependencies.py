"""The only module that knows both a port and its adapter. Plain functions: the worker calls them
with a session of its own."""

from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.repositories import ProductRepository, SubscriberRepository, TopicRepository
from src.persistency.repositories.product.product_repository_adapter import (
    ProductRepositoryAdapter,
)
from src.persistency.repositories.subscriber.subscriber_repository_adapter import (
    SubscriberRepositoryAdapter,
)
from src.persistency.repositories.topic.topic_repository_adapter import TopicRepositoryAdapter
from src.persistency.transactions import UnitOfWork
from src.persistency.transactions.unit_of_work_adapter import UnitOfWorkAdapter


def unit_of_work(session: AsyncSession) -> UnitOfWork:
    return UnitOfWorkAdapter(session)


def product_repository(session: AsyncSession) -> ProductRepository:
    return ProductRepositoryAdapter(session)


def subscriber_repository(session: AsyncSession) -> SubscriberRepository:
    return SubscriberRepositoryAdapter(session)


def topic_repository(session: AsyncSession) -> TopicRepository:
    return TopicRepositoryAdapter(session)
