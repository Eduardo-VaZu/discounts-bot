from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from src.notifications.telegram_notifier_adapter import TelegramNotifierAdapter


async def test_sends_the_text_to_every_subscribed_chat() -> None:
    bot, forget_chat = AsyncMock(), AsyncMock()

    await TelegramNotifierAdapter(bot, AsyncMock(return_value=[1, 2]), forget_chat).notify("hi")

    assert [c.args for c in bot.send_message.call_args_list] == [(1, "hi"), (2, "hi")]
    # The text is HTML and a link in it must not open a preview per product.
    kwargs = bot.send_message.call_args.kwargs
    assert kwargs["parse_mode"] == "HTML"
    assert kwargs["link_preview_options"].is_disabled
    forget_chat.assert_not_called()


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


async def test_a_chat_that_blocked_the_bot_is_forgotten_and_the_others_still_get_it() -> None:
    bot, forget_chat = AsyncMock(), AsyncMock()
    blocked = TelegramForbiddenError(method=MagicMock(), message="Forbidden: bot was blocked")
    bot.send_message.side_effect = [blocked, MagicMock()]

    await TelegramNotifierAdapter(bot, AsyncMock(return_value=[1, 2]), forget_chat).notify("hi")

    forget_chat.assert_awaited_once_with(1)
    assert bot.send_message.call_count == 2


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
