import asyncio
import logging
import time
from collections.abc import Awaitable, Callable

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import LinkPreviewOptions

from src.notifications.notifier import Notifier

logger = logging.getLogger(__name__)

# Telegram answers 429 past about 20 messages a minute in a group and 1 a second in a private
# chat. Spacing the sends below that keeps a burst of offers from being refused; 3.5 s, not 3,
# because 3 s is exactly 20 a minute and a flood answer still came back.
GROUP_INTERVAL = 3.5
PRIVATE_INTERVAL = 1.0
# A flood ban longer than this is not worth waiting for: the offer stays unrecorded and the next
# round selects it again.
MAX_FLOOD_WAIT = 60
# What Telegram answers to an edit that has nothing left to do.
NOTHING_TO_EDIT = ("message to edit not found", "message is not modified")
# What Telegram answers to a topic that will refuse every send until someone changes the group.
TOPIC_UNWRITABLE = (
    "message thread not found",
    "TOPIC_CLOSED",
    "TOPIC_DELETED",
    "not enough rights",
)


class TelegramNotifierAdapter(Notifier):
    def __init__(
        self,
        bot: Bot,
        list_chats: Callable[[], Awaitable[list[int]]],
        forget_chat: Callable[[int], Awaitable[None]],
        pause_topic: Callable[[int, int], Awaitable[None]],
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._bot = bot
        self._list_chats = list_chats
        self._forget_chat = forget_chat
        self._pause_topic = pause_topic
        self._clock = clock
        self._sleep = sleep
        # When each chat may get its next message.
        self._free_at: dict[int, float] = {}

    async def subscribers(self) -> list[int]:
        return await self._list_chats()

    async def notify_topic(self, chat_id: int, thread_id: int | None, text: str) -> int | None:
        # A topic deleted by hand or a bot with no right to write there must not stop the round;
        # the caller learns it from the None and keeps the offers for the next round.
        try:
            return await self._send(chat_id, text, thread_id)
        except TelegramForbiddenError as error:
            await self._forget(chat_id)
            if thread_id is not None:  # the bot was taken out of the group of the topic
                await self._pause(chat_id, thread_id, error.message)
            return None
        except TelegramAPIError as error:
            if thread_id is not None and any(why in error.message for why in TOPIC_UNWRITABLE):
                await self._pause(chat_id, thread_id, error.message)
                return None
            logger.exception("could not publish in topic %s of chat %s", thread_id, chat_id)
            return None

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        async def edit() -> None:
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

        try:
            await self._paced(chat_id, edit)  # one turn for the edit, even when it needs two calls
        except TelegramBadRequest as error:
            if any(done in error.message for done in NOTHING_TO_EDIT):
                # Deleted by an admin, or already saying this: asking again would change nothing.
                logger.warning(
                    "message %s of chat %s needs no edit: %s", message_id, chat_id, error.message
                )
                return True
            logger.exception("could not edit message %s of chat %s", message_id, chat_id)
            return False
        except TelegramAPIError:
            logger.exception("could not edit message %s of chat %s", message_id, chat_id)
            return False
        return True

    async def _send(self, chat_id: int, text: str, thread_id: int | None) -> int:
        sent = await self._paced(
            chat_id,
            lambda: self._bot.send_message(
                chat_id,
                text,
                message_thread_id=thread_id,
                parse_mode=ParseMode.HTML,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            ),
        )
        return sent.message_id

    async def _forget(self, chat_id: int) -> None:
        # The user blocked the bot or left the chat: it will not get any message.
        logger.info("chat %s blocked the bot, it is unsubscribed", chat_id)
        await self._forget_chat(chat_id)

    async def _pause(self, chat_id: int, thread_id: int, why: str) -> None:
        logger.warning(
            "topic %s of chat %s cannot be written to, it is paused: %s", thread_id, chat_id, why
        )
        await self._pause_topic(chat_id, thread_id)

    async def _paced[T](self, chat_id: int, call: Callable[[], Awaitable[T]]) -> T:
        """Runs a call to Telegram no sooner than the chat's pace allows. If Telegram still says
        to slow down, it waits what it asks and tries once more; a second refusal propagates."""
        await self._wait_turn(chat_id)
        try:
            return await call()
        except TelegramRetryAfter as error:
            if error.retry_after > MAX_FLOOD_WAIT:
                raise
            logger.warning("chat %s is flooded, waiting %s s", chat_id, error.retry_after)
            await self._sleep(error.retry_after)
            await self._wait_turn(chat_id)
            return await call()

    async def _wait_turn(self, chat_id: int) -> None:
        now = self._clock()
        turn = max(now, self._free_at.get(chat_id, now))
        interval = GROUP_INTERVAL if chat_id < 0 else PRIVATE_INTERVAL
        # The turn is taken before waiting, so two sends at once never get the same one.
        self._free_at[chat_id] = turn + interval
        if turn > now:
            await self._sleep(turn - now)
