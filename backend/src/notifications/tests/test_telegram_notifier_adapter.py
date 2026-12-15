import logging
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from src.notifications.telegram_notifier_adapter import TelegramNotifierAdapter


async def test_the_subscribers_are_the_chats_the_list_gives() -> None:
    notifier = TelegramNotifierAdapter(AsyncMock(), AsyncMock(return_value=[1, 2]), AsyncMock())

    assert await notifier.subscribers() == [1, 2]


async def test_a_topic_gets_the_text_in_its_own_thread() -> None:
    bot = AsyncMock()
    bot.send_message.return_value.message_id = 901

    delivered = await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).notify_topic(
        -100, 45, "offers"
    )

    assert delivered == 901  # the id of the message, to edit it later
    assert bot.send_message.call_args.args == (-100, "offers")
    kwargs = bot.send_message.call_args.kwargs
    assert kwargs["message_thread_id"] == 45
    assert kwargs["parse_mode"] == "HTML"
    assert kwargs["link_preview_options"].is_disabled


async def test_a_topic_that_cannot_be_written_to_is_reported_as_not_delivered() -> None:
    bot = AsyncMock()
    bot.send_message.side_effect = TelegramBadRequest(
        method=MagicMock(), message="message thread not found"
    )

    delivered = await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).notify_topic(
        -100, 45, "offers"
    )

    assert delivered is None


async def test_a_text_to_a_chat_that_blocked_the_bot_forgets_the_chat() -> None:
    bot, forget_chat = AsyncMock(), AsyncMock()
    bot.send_message.side_effect = TelegramForbiddenError(
        method=MagicMock(), message="Forbidden: bot was blocked by the user"
    )

    delivered = await TelegramNotifierAdapter(bot, AsyncMock(), forget_chat).notify_topic(
        5, None, "offer"
    )

    assert delivered is None
    forget_chat.assert_awaited_once_with(5)


async def test_a_photo_to_a_chat_that_blocked_the_bot_forgets_the_chat() -> None:
    bot, forget_chat = AsyncMock(), AsyncMock()
    bot.send_photo.side_effect = TelegramForbiddenError(
        method=MagicMock(), message="Forbidden: bot was blocked by the user"
    )

    delivered = await TelegramNotifierAdapter(bot, AsyncMock(), forget_chat).notify_topic_photo(
        5, None, "https://x/p.jpg", "cap", []
    )

    assert delivered is None
    forget_chat.assert_awaited_once_with(5)


async def test_a_message_with_no_thread_goes_to_the_chat_itself() -> None:
    bot = AsyncMock()

    await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).notify_topic(5, None, "offer")

    assert bot.send_message.call_args.kwargs["message_thread_id"] is None


async def test_a_topic_photo_goes_with_its_caption_and_buttons_in_its_own_thread() -> None:
    bot = AsyncMock()
    bot.send_photo.return_value.message_id = 902

    delivered = await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).notify_topic_photo(
        -100, 45, "https://x/p.jpg", "cap", [("Ver", "https://x/1"), ("Carrito", "https://x/c")]
    )

    assert delivered == 902
    assert bot.send_photo.call_args.args == (-100, "https://x/p.jpg")
    kwargs = bot.send_photo.call_args.kwargs
    assert kwargs["caption"] == "cap"
    assert kwargs["message_thread_id"] == 45
    assert kwargs["parse_mode"] == "HTML"
    rows = kwargs["reply_markup"].inline_keyboard
    assert [(b.text, b.url) for b in rows[0]] == [
        ("Ver", "https://x/1"),
        ("Carrito", "https://x/c"),
    ]


async def test_a_photo_telegram_cannot_fetch_is_reported_as_not_delivered() -> None:
    bot = AsyncMock()
    bot.send_photo.side_effect = TelegramBadRequest(
        method=MagicMock(), message="wrong file identifier/HTTP URL specified"
    )

    delivered = await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).notify_topic_photo(
        -100, 45, "https://x/bad", "cap", []
    )

    assert delivered is None


async def test_a_photo_telegram_cannot_fetch_is_a_one_line_warning_not_an_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    bot = AsyncMock()
    bot.send_photo.side_effect = TelegramBadRequest(
        method=MagicMock(), message="Bad Request: failed to get HTTP URL content"
    )

    with caplog.at_level(logging.WARNING):
        await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).notify_topic_photo(
            -100, 45, "https://x/bad", "cap", []
        )

    [record] = caplog.records
    assert record.levelno == logging.WARNING and record.exc_info is None


async def test_editing_a_text_message_rewrites_its_text() -> None:
    bot = AsyncMock()

    edited = await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).edit_topic_message(
        -100, 901, "new"
    )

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

    edited = await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).edit_topic_message(
        -100, 902, "new"
    )

    assert edited
    kwargs = bot.edit_message_caption.call_args.kwargs
    assert (kwargs["chat_id"], kwargs["message_id"], kwargs["caption"]) == (-100, 902, "new")
    assert kwargs["parse_mode"] == "HTML"


async def test_an_edit_telegram_refuses_is_reported_as_not_done() -> None:
    bot = AsyncMock()
    bot.edit_message_text.side_effect = TelegramBadRequest(
        method=MagicMock(), message="message to edit not found"
    )

    edited = await TelegramNotifierAdapter(bot, AsyncMock(), AsyncMock()).edit_topic_message(
        -100, 901, "new"
    )

    assert not edited
    bot.edit_message_caption.assert_not_called()
