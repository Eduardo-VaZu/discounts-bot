from abc import ABC, abstractmethod
from collections.abc import Sequence


class Notifier(ABC):
    """Tells the people who follow the stores what changed."""

    @abstractmethod
    async def subscribers(self) -> list[int]:
        """The chats that get the price drops: those that said /start and are still allowed."""

    @abstractmethod
    async def notify_topic(self, chat_id: int, thread_id: int | None, text: str) -> int | None:
        """Sends the text to a chat, in one topic when it is a forum group (`thread_id` None is
        the chat itself); the id of the message, or None when it was not delivered."""

    @abstractmethod
    async def notify_topic_photo(
        self,
        chat_id: int,
        thread_id: int | None,
        photo_url: str,
        caption: str,
        buttons: Sequence[tuple[str, str]],
    ) -> int | None:
        """Sends a photo to a chat or one of its topics with a caption and link buttons,
        (label, url); the id of the message, or None when it was not delivered (also when the
        picture cannot be fetched)."""

    @abstractmethod
    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        """Rewrites a message the bot published (the caption, when it is a photo); whether it
        was done. A message with no buttons left has lost them."""
