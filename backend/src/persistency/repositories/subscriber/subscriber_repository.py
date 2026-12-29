from abc import abstractmethod

from src.persistency.models import Subscriber
from src.persistency.repositories.base_repository import BaseRepository


class SubscriberRepository(BaseRepository[Subscriber]):
    @abstractmethod
    async def add_if_missing(self, chat_id: int) -> None:
        """Saves the chat; one that is already saved stays as it is."""

    @abstractmethod
    async def set_stopped(self, chat_id: int, stopped: bool) -> None:
        """Remembers whether the chat said /stop, saving the chat when it is new."""

    @abstractmethod
    async def find_to_tell(self) -> list[Subscriber]:
        """The chats that get the price drops: they have not said /stop and have no active topic,
        since a group with topics already gets those offers there."""
