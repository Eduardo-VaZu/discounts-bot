import logging

from src.notifications.notifier import Notifier

logger = logging.getLogger(__name__)


class LogNotifierAdapter(Notifier):
    """Used when there is no TELEGRAM_BOT_TOKEN: the changes go to the worker's log."""

    async def notify(self, text: str) -> None:
        logger.info("%s", text)
