from abc import ABC, abstractmethod


class Notifier(ABC):
    """Tells the people who follow the stores what changed."""

    @abstractmethod
    async def subscribers(self) -> list[int]:
        """The chats that get the price drops: those that said /start and are still allowed."""

    @abstractmethod
    async def notify_topic(
        self, chat_id: int, thread_id: int | None, text: str, image_url: str | None = None
    ) -> int | None:
        """Sends the text to a chat, in one topic when it is a forum group (`thread_id` None is
        the chat itself), with the image as its preview when there is one; the id of the
        message, or None when it was not delivered."""

    @abstractmethod
    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        """Rewrites a message the bot published (the caption, when an older one is a photo);
        whether it was done. An older photo message loses its buttons."""
