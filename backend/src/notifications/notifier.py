from abc import ABC, abstractmethod
from collections.abc import Sequence


class Notifier(ABC):
    """Tells the people who follow the stores what changed."""

    @abstractmethod
    async def notify(self, text: str) -> None: ...

    @abstractmethod
    async def notify_topic(self, chat_id: int, thread_id: int, text: str) -> int | None:
        """Publishes the text in one topic of a forum group; the id of the message, or None when
        it was not delivered."""

    @abstractmethod
    async def notify_topic_photo(
        self,
        chat_id: int,
        thread_id: int,
        photo_url: str,
        caption: str,
        buttons: Sequence[tuple[str, str]],
    ) -> int | None:
        """Publishes a photo in one topic with a caption and link buttons, (label, url); the id of
        the message, or None when it was not delivered (also when the picture cannot be
        fetched)."""

    @abstractmethod
    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        """Rewrites a message the bot published (the caption, when it is a photo); whether it
        was done. A message with no buttons left has lost them."""
