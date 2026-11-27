from unittest.mock import AsyncMock

from src.bot.messages import start_text, stop_text
from src.bot.telegram_router import start, stop
from src.use_cases.subscribers.subscribe_chat import SubscribeChatCommand
from src.use_cases.subscribers.unsubscribe_chat import UnsubscribeChatCommand


async def test_start_subscribes_the_chat_and_greets() -> None:
    message, subscribe_chat = AsyncMock(), AsyncMock()
    message.chat.id = 7

    await start(message, subscribe_chat)

    subscribe_chat.assert_awaited_once_with(SubscribeChatCommand(chat_id=7))
    message.answer.assert_awaited_once_with(start_text())


async def test_stop_unsubscribes_the_chat_and_says_so() -> None:
    message, unsubscribe_chat = AsyncMock(), AsyncMock()
    message.chat.id = 7

    await stop(message, unsubscribe_chat)

    unsubscribe_chat.assert_awaited_once_with(UnsubscribeChatCommand(chat_id=7))
    message.answer.assert_awaited_once_with(stop_text())
