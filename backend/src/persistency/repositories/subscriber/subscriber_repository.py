from abc import abstractmethod

from src.persistency.models import Subscriber
from src.persistency.repositories.base_repository import BaseRepository


class SubscriberRepository(BaseRepository[Subscriber]):
    @abstractmethod
    async def add_if_missing(self, chat_id: int) -> None:
        """Saves the chat; one that is already saved stays as it is."""

    @abstractmethod
    async def remove(self, chat_id: int) -> None:
        """Deletes the chat; one that is not saved is not an error."""
