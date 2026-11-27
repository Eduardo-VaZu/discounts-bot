"""The only module that knows both a port and its adapter. Plain functions: FastAPI binds them
with Depends, and the worker calls them with a session of its own."""

from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.checks.database import DatabaseCheck
from src.persistency.checks.database.database_check_adapter import DatabaseCheckAdapter
from src.persistency.repositories import ProductRepository, SubscriberRepository
from src.persistency.repositories.product.product_repository_adapter import (
    ProductRepositoryAdapter,
)
from src.persistency.repositories.subscriber.subscriber_repository_adapter import (
    SubscriberRepositoryAdapter,
)
from src.persistency.transactions import UnitOfWork
from src.persistency.transactions.unit_of_work_adapter import UnitOfWorkAdapter


def database_check() -> DatabaseCheck:
    return DatabaseCheckAdapter(get_engine())


def unit_of_work(session: AsyncSession) -> UnitOfWork:
    return UnitOfWorkAdapter(session)


def product_repository(session: AsyncSession) -> ProductRepository:
    return ProductRepositoryAdapter(session)


def subscriber_repository(session: AsyncSession) -> SubscriberRepository:
    return SubscriberRepositoryAdapter(session)
