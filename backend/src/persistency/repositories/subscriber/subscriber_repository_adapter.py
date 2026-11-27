from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, delete
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.models import Subscriber
from src.persistency.repositories.base_repository_adapter import BaseRepositoryAdapter
from src.persistency.repositories.subscriber.subscriber_repository import SubscriberRepository


class SubscriberRepositoryAdapter(BaseRepositoryAdapter[Subscriber], SubscriberRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Subscriber)

    async def add_if_missing(self, chat_id: int) -> None:
        # The unique index decides, so two /start at once cannot save the chat twice.
        statement = (
            insert(Subscriber)
            .values(id=uuid4(), chat_id=chat_id)
            .on_conflict_do_nothing(index_elements=["chat_id"])
        )
        await self._session.exec(statement)

    async def remove(self, chat_id: int) -> None:
        await self._session.exec(delete(Subscriber).where(col(Subscriber.chat_id) == chat_id))
