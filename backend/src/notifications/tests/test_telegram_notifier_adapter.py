from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import TelegramForbiddenError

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


async def test_a_chat_that_blocked_the_bot_is_forgotten_and_the_others_still_get_it() -> None:
    bot, forget_chat = AsyncMock(), AsyncMock()
    blocked = TelegramForbiddenError(method=MagicMock(), message="Forbidden: bot was blocked")
    bot.send_message.side_effect = [blocked, None]

    await TelegramNotifierAdapter(bot, AsyncMock(return_value=[1, 2]), forget_chat).notify("hi")

    forget_chat.assert_awaited_once_with(1)
    assert bot.send_message.call_count == 2
