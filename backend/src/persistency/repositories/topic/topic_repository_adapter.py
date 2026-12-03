from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.models import Topic
from src.persistency.repositories.base_repository_adapter import BaseRepositoryAdapter
from src.persistency.repositories.topic.topic_repository import TopicRepository


class TopicRepositoryAdapter(BaseRepositoryAdapter[Topic], TopicRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, Topic)

    async def find_by_chat(self, chat_id: int) -> list[Topic]:
        statement = (
            select(Topic)
            .where(Topic.chat_id == chat_id)
            .order_by(col(Topic.min_percent).desc(), col(Topic.name))
        )
        return list((await self._session.exec(statement)).all())

    async def find_by_chat_and_thread(self, chat_id: int, thread_id: int) -> Topic | None:
        statement = select(Topic).where(Topic.chat_id == chat_id, Topic.thread_id == thread_id)
        return (await self._session.exec(statement)).first()

    async def find_enabled(self) -> list[Topic]:
        statement = select(Topic).where(col(Topic.enabled).is_(True))
        return list((await self._session.exec(statement)).all())

    async def remove(self, topic: Topic) -> None:
        await self._session.delete(topic)
        await self._session.flush()  # never commit here: the unit of work does
