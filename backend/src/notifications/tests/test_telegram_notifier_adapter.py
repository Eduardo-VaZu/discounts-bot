from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError

from src.notifications.telegram_notifier_adapter import TelegramNotifierAdapter


async def test_the_subscribers_are_the_chats_the_list_gives() -> None:
    notifier = TelegramNotifierAdapter(
        AsyncMock(), AsyncMock(return_value=[1, 2]), AsyncMock(), AsyncMock()
    )

    assert await notifier.subscribers() == [1, 2]


async def test_a_topic_gets_the_text_in_its_own_thread() -> None:
    bot = AsyncMock()
    bot.send_message.return_value.message_id = 901

    delivered = await TelegramNotifierAdapter(
        bot, AsyncMock(), AsyncMock(), AsyncMock()
    ).notify_topic(-100, 45, "offers")

    assert delivered == 901  # the id of the message, to edit it later
    assert bot.send_message.call_args.args == (-100, "offers")
    kwargs = bot.send_message.call_args.kwargs
    assert kwargs["message_thread_id"] == 45
    assert kwargs["parse_mode"] == "HTML"
    assert kwargs["link_preview_options"].is_disabled


async def test_a_message_never_shows_a_link_preview_or_picture() -> None:
    bot = AsyncMock()
    notifier = TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock(), AsyncMock())

    await notifier.notify_topic(-100, 45, "offer with https://example.com/tv in it")

    assert bot.send_message.call_args.kwargs["link_preview_options"].is_disabled


async def test_a_topic_that_cannot_be_written_to_is_reported_as_not_delivered() -> None:
    bot = AsyncMock()
    bot.send_message.side_effect = TelegramBadRequest(
        method=MagicMock(), message="message thread not found"
    )

    delivered = await TelegramNotifierAdapter(
        bot, AsyncMock(), AsyncMock(), AsyncMock()
    ).notify_topic(-100, 45, "offers")

    assert delivered is None


async def test_a_text_to_a_chat_that_blocked_the_bot_forgets_the_chat() -> None:
    bot, forget_chat = AsyncMock(), AsyncMock()
    bot.send_message.side_effect = TelegramForbiddenError(
        method=MagicMock(), message="Forbidden: bot was blocked by the user"
    )

    delivered = await TelegramNotifierAdapter(
        bot, AsyncMock(), forget_chat, AsyncMock()
    ).notify_topic(5, None, "offer")

    assert delivered is None
    forget_chat.assert_awaited_once_with(5)


async def test_a_message_with_no_thread_goes_to_the_chat_itself() -> None:
    bot = AsyncMock()

    await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock(), AsyncMock()).notify_topic(
        5, None, "offer"
    )

    assert bot.send_message.call_args.kwargs["message_thread_id"] is None


async def test_editing_a_text_message_rewrites_its_text() -> None:
    bot = AsyncMock()

    edited = await TelegramNotifierAdapter(
        bot, AsyncMock(), AsyncMock(), AsyncMock()
    ).edit_topic_message(-100, 901, "new")

    assert edited
    kwargs = bot.edit_message_text.call_args.kwargs
    assert (kwargs["chat_id"], kwargs["message_id"], kwargs["text"]) == (-100, 901, "new")
    assert kwargs["parse_mode"] == "HTML"
    bot.edit_message_caption.assert_not_called()


async def test_editing_a_photo_message_rewrites_its_caption() -> None:
    bot = AsyncMock()
    bot.edit_message_text.side_effect = TelegramBadRequest(
        method=MagicMock(), message="Bad Request: there is no text in the message to edit"
    )

    edited = await TelegramNotifierAdapter(
        bot, AsyncMock(), AsyncMock(), AsyncMock()
    ).edit_topic_message(-100, 902, "new")

    assert edited
    kwargs = bot.edit_message_caption.call_args.kwargs
    assert (kwargs["chat_id"], kwargs["message_id"], kwargs["caption"]) == (-100, 902, "new")
    assert kwargs["parse_mode"] == "HTML"


async def test_an_edit_telegram_refuses_is_reported_as_not_done() -> None:
    bot = AsyncMock()
    bot.edit_message_text.side_effect = TelegramBadRequest(
        method=MagicMock(), message="message can't be edited"
    )

    edited = await TelegramNotifierAdapter(
        bot, AsyncMock(), AsyncMock(), AsyncMock()
    ).edit_topic_message(-100, 901, "new")

    assert not edited
    bot.edit_message_caption.assert_not_called()


@pytest.mark.parametrize("answer", ["message to edit not found", "message is not modified"])
async def test_an_edit_with_nothing_left_to_do_counts_as_done(answer: str) -> None:
    bot = AsyncMock()
    bot.edit_message_text.side_effect = TelegramBadRequest(method=MagicMock(), message=answer)

    edited = await TelegramNotifierAdapter(
        bot, AsyncMock(), AsyncMock(), AsyncMock()
    ).edit_topic_message(-100, 901, "new")

    assert edited


async def refused_send(error: Exception, chat_id: int, thread_id: int | None) -> AsyncMock:
    """Sends once to a chat Telegram answers with `error`; gives what was asked to pause."""
    bot, pause_topic = AsyncMock(), AsyncMock()
    bot.send_message.side_effect = error
    notifier = TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock(), pause_topic)

    assert await notifier.notify_topic(chat_id, thread_id, "offer") is None
    return pause_topic


@pytest.mark.parametrize(
    "error",
    [
        TelegramBadRequest(method=MagicMock(), message="Bad Request: message thread not found"),
        TelegramBadRequest(method=MagicMock(), message="Bad Request: TOPIC_CLOSED"),
        TelegramBadRequest(method=MagicMock(), message="Bad Request: TOPIC_DELETED"),
        TelegramBadRequest(
            method=MagicMock(),
            message="Bad Request: not enough rights to send text messages to the chat",
        ),
        TelegramForbiddenError(
            method=MagicMock(), message="Forbidden: bot was kicked from the supergroup chat"
        ),
    ],
)
async def test_a_topic_the_bot_can_no_longer_write_to_is_paused(error: Exception) -> None:
    pause_topic = await refused_send(error, -100, 45)

    pause_topic.assert_awaited_once_with(-100, 45)


@pytest.mark.parametrize(
    "error",
    [
        TelegramBadRequest(method=MagicMock(), message="Bad Request: message is too long"),
        TelegramNetworkError(method=MagicMock(), message="Request timeout error"),
    ],
)
async def test_a_refusal_that_may_pass_does_not_pause_the_topic(error: Exception) -> None:
    pause_topic = await refused_send(error, -100, 45)

    pause_topic.assert_not_awaited()


async def test_a_chat_with_no_topic_pauses_nothing() -> None:
    error = TelegramForbiddenError(method=MagicMock(), message="Forbidden: bot was blocked")

    pause_topic = await refused_send(error, 5, None)

    pause_topic.assert_not_awaited()
