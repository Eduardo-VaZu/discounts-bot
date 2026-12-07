from abc import ABC, abstractmethod


class Notifier(ABC):
    """Tells the people who follow the stores what changed."""

    @abstractmethod
    async def notify(self, text: str) -> None: ...

    @abstractmethod
    async def notify_topic(self, chat_id: int, thread_id: int, text: str) -> bool:
        """Publishes the text in one topic of a forum group; whether it was delivered."""
