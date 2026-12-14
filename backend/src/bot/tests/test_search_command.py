from decimal import Decimal
from unittest.mock import AsyncMock

from src.bot.messages import no_products_found_text, offer_text, search_usage_text
from src.bot.telegram_router import search
from src.bot.tests.fake_notifier import FakeNotifier
from src.use_cases.products import ProductContract
from src.use_cases.products.search_products import SearchProductsQuery


def product(name: str, list_price: str = "120") -> ProductContract:
    return ProductContract(
        store="tienda",
        name=name,
        category="Tecnologia/TV",
        url="https://example.com/p",
        price=Decimal("90"),
        list_price=Decimal(list_price),
    )


def message_in(chat_id: int = 55) -> AsyncMock:
    message = AsyncMock()
    message.chat.id = chat_id
    message.is_topic_message = False
    message.message_thread_id = None
    return message


async def test_every_product_found_goes_as_its_own_message() -> None:
    message, command, find, notifier = message_in(), AsyncMock(), AsyncMock(), FakeNotifier()
    command.args = " televisor "
    found = [product("A"), product("B")]
    find.return_value = found

    await search(message, command, find, notifier)

    find.assert_awaited_once_with(SearchProductsQuery(text="televisor"))
    assert notifier.texts == [(55, None, offer_text(p)) for p in found]
    message.answer.assert_not_called()


async def test_a_product_without_discount_shows_only_its_price() -> None:
    message, command, find, notifier = message_in(), AsyncMock(), AsyncMock(), FakeNotifier()
    command.args = "tv"
    find.return_value = [product("A", list_price="90")]

    await search(message, command, find, notifier)

    assert "<s>" not in notifier.texts[0][2] and "-0%" not in notifier.texts[0][2]


async def test_finding_nothing_says_so() -> None:
    message, command, find, notifier = message_in(), AsyncMock(), AsyncMock(), FakeNotifier()
    command.args = "zzz"
    find.return_value = []

    await search(message, command, find, notifier)

    message.answer.assert_awaited_once_with(no_products_found_text())
    assert notifier.texts == []


async def test_a_search_with_no_text_shows_how_to_use_it() -> None:
    message, command, find, notifier = message_in(), AsyncMock(), AsyncMock(), FakeNotifier()
    command.args = None

    await search(message, command, find, notifier)

    message.answer.assert_awaited_once_with(search_usage_text())
    find.assert_not_called()
