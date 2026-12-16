import logging

from src.notifications.notifier import Notifier

logger = logging.getLogger(__name__)


class LogNotifierAdapter(Notifier):
    """Used when there is no TELEGRAM_BOT_TOKEN: the changes go to the worker's log."""

    async def subscribers(self) -> list[int]:
        return [0]  # one stand-in chat, so a price drop is logged once

    async def notify_topic(
        self, chat_id: int, thread_id: int | None, text: str, image_url: str | None = None
    ) -> int | None:
        logger.info("topic %s of chat %s: %s (%s)", thread_id, chat_id, text, image_url)
        return 0  # nothing was sent, so there is no real message id

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        logger.info("edit message %s of chat %s: %s", message_id, chat_id, text)
        return True
