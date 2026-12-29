from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.models import Subscriber, Topic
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

    async def set_stopped(self, chat_id: int, stopped: bool) -> None:
        statement = (
            insert(Subscriber)
            .values(id=uuid4(), chat_id=chat_id, stopped=stopped)
            .on_conflict_do_update(index_elements=["chat_id"], set_={"stopped": stopped})
        )
        await self._session.exec(statement)

    async def find_to_tell(self) -> list[Subscriber]:
        with_topics = select(Topic.chat_id).where(col(Topic.enabled).is_(True))
        statement = select(Subscriber).where(
            col(Subscriber.stopped).is_(False), col(Subscriber.chat_id).not_in(with_topics)
        )
        return list((await self._session.exec(statement)).all())
