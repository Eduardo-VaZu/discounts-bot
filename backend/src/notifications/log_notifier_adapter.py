import logging

from src.notifications.notifier import Notifier

logger = logging.getLogger(__name__)


class LogNotifierAdapter(Notifier):
    """Used when there is no TELEGRAM_BOT_TOKEN: the changes go to the worker's log."""

    async def notify(self, text: str) -> None:
        logger.info("%s", text)

    async def notify_topic(self, chat_id: int, thread_id: int, text: str) -> bool:
        logger.info("topic %s of chat %s: %s", thread_id, chat_id, text)
        return True
