from abc import abstractmethod

from src.persistency.models import Topic
from src.persistency.repositories.base_repository import BaseRepository


class TopicRepository(BaseRepository[Topic]):
    @abstractmethod
    async def find_by_chat(self, chat_id: int) -> list[Topic]:
        """The topics of a chat, the biggest discounts first."""

    @abstractmethod
    async def find_by_chat_and_thread(self, chat_id: int, thread_id: int) -> Topic | None:
        """The topic of that thread of that chat, if it has one."""

    @abstractmethod
    async def find_enabled(self) -> list[Topic]:
        """The topics of every chat that are not paused."""

    @abstractmethod
    async def remove(self, topic: Topic) -> None:
        """Deletes the topic and, with it, the offers it published."""
