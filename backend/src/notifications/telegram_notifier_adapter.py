import logging
from collections.abc import Sequence

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from src.notifications.notifier import Notifier

logger = logging.getLogger(__name__)


class TelegramNotifierAdapter(Notifier):
    def __init__(self, bot: Bot, chat_ids: Sequence[int]) -> None:
        self._bot = bot
        self._chat_ids = chat_ids

    async def notify(self, text: str) -> None:
        for chat_id in self._chat_ids:
            # One chat that blocked the bot never keeps the message from the others.
            try:
                await self._bot.send_message(chat_id, text)
            except TelegramAPIError:
                logger.exception("could not notify chat %s", chat_id)
