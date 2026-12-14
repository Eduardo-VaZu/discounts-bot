import logging
from collections.abc import Sequence

from src.notifications.notifier import Notifier

logger = logging.getLogger(__name__)


class LogNotifierAdapter(Notifier):
    """Used when there is no TELEGRAM_BOT_TOKEN: the changes go to the worker's log."""

    async def subscribers(self) -> list[int]:
        return [0]  # one stand-in chat, so a price drop is logged once

    async def notify_topic(self, chat_id: int, thread_id: int | None, text: str) -> int | None:
        logger.info("topic %s of chat %s: %s", thread_id, chat_id, text)
        return 0  # nothing was sent, so there is no real message id

    async def notify_topic_photo(
        self,
        chat_id: int,
        thread_id: int | None,
        photo_url: str,
        caption: str,
        buttons: Sequence[tuple[str, str]],
    ) -> int | None:
        logger.info(
            "topic %s of chat %s: %s (%s) %s", thread_id, chat_id, caption, photo_url, buttons
        )
        return 0

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        logger.info("edit message %s of chat %s: %s", message_id, chat_id, text)
        return True
