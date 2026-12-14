import logging
from collections.abc import Awaitable, Callable, Sequence

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, LinkPreviewOptions

from src.notifications.notifier import Notifier

logger = logging.getLogger(__name__)


class TelegramNotifierAdapter(Notifier):
    def __init__(
        self,
        bot: Bot,
        list_chats: Callable[[], Awaitable[list[int]]],
        forget_chat: Callable[[int], Awaitable[None]],
    ) -> None:
        self._bot = bot
        self._list_chats = list_chats
        self._forget_chat = forget_chat

    async def notify(self, text: str) -> None:
        for chat_id in await self._list_chats():
            # One chat that fails never keeps the message from the others.
            try:
                await self._send(chat_id, text)
            except TelegramForbiddenError:
                # The user blocked the bot or left the chat: they will not get any message.
                logger.info("chat %s blocked the bot, it is unsubscribed", chat_id)
                await self._forget_chat(chat_id)
            except TelegramAPIError:
                logger.exception("could not notify chat %s", chat_id)

    async def notify_topic(self, chat_id: int, thread_id: int, text: str) -> int | None:
        # A topic deleted by hand or a bot with no right to write there must not stop the round;
        # the caller learns it from the None and keeps the offers for the next round.
        try:
            return await self._send(chat_id, text, thread_id)
        except TelegramAPIError:
            logger.exception("could not publish in topic %s of chat %s", thread_id, chat_id)
            return None

    async def notify_topic_photo(
        self,
        chat_id: int,
        thread_id: int,
        photo_url: str,
        caption: str,
        buttons: Sequence[tuple[str, str]],
    ) -> int | None:
        # A picture Telegram cannot fetch is a refusal like any other: the caller sends text.
        try:
            sent = await self._bot.send_photo(
                chat_id,
                photo_url,
                caption=caption,
                message_thread_id=thread_id,
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[[InlineKeyboardButton(text=t, url=u) for t, u in buttons]]
                ),
            )
        except TelegramAPIError:
            logger.exception("could not send a photo to topic %s of chat %s", thread_id, chat_id)
            return None
        return sent.message_id

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        try:
            try:
                await self._bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=message_id,
                    text=text,
                    parse_mode=ParseMode.HTML,
                    link_preview_options=LinkPreviewOptions(is_disabled=True),
                )
            except TelegramBadRequest as error:
                # A photo has a caption, not a text: Telegram says so, and the caption is edited.
                if "no text in the message" not in error.message:
                    raise
                await self._bot.edit_message_caption(
                    chat_id=chat_id, message_id=message_id, caption=text, parse_mode=ParseMode.HTML
                )
        except TelegramAPIError:
            logger.exception("could not edit message %s of chat %s", message_id, chat_id)
            return False
        return True

    async def _send(self, chat_id: int, text: str, thread_id: int | None = None) -> int:
        sent = await self._bot.send_message(
            chat_id,
            text,
            message_thread_id=thread_id,
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
        return sent.message_id
