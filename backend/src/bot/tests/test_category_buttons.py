from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from aiogram.types import Message

from src.bot.category_callbacks import ShowExcel, ShowOffers
from src.bot.keyboards import categories_keyboard, excel_keyboard
from src.bot.messages import (
    categories_prompt_text,
    excel_prompt_text,
    no_offers_saved_text,
    offer_text,
)
from src.bot.telegram_router import categories, show_excel, show_offers
from src.bot.tests.fake_notifier import FakeNotifier
from src.use_cases.products import CategoryContract, ProductContract
from src.use_cases.products.search_discounted_products import SearchDiscountedProductsQuery


def offer(name: str) -> ProductContract:
    return ProductContract(
        store="tienda",
        name=name,
        category="Bebidas/Aguas",
        url="https://example.com/p",
        price=Decimal("90"),
        list_price=Decimal("120"),
    )


def press() -> tuple[MagicMock, AsyncMock]:
    """A button press and the message the bot answers on."""
    message = MagicMock(spec=Message)
    message.answer = AsyncMock()
    message.answer_document = AsyncMock()
    message.chat = MagicMock(id=55)
    message.is_topic_message = False
    callback = MagicMock()
    callback.answer = AsyncMock()
    callback.message = message
    return callback, message.answer


async def test_categories_offers_a_button_per_department() -> None:
    message, list_categories = AsyncMock(), AsyncMock()
    found = [CategoryContract(name="Bebidas", offers=3)]
    list_categories.return_value = found

    await categories(message, list_categories)

    message.answer.assert_awaited_once_with(
        categories_prompt_text(), reply_markup=categories_keyboard(found)
    )


async def test_categories_with_no_offers_says_so_with_no_buttons() -> None:
    message, list_categories = AsyncMock(), AsyncMock()
    list_categories.return_value = []

    await categories(message, list_categories)

    message.answer.assert_awaited_once_with(no_offers_saved_text())


async def test_pressing_a_category_shows_its_offers_one_by_one_with_the_excel_button() -> None:
    callback, answer = press()
    search, notifier = AsyncMock(return_value=[offer("A")]), FakeNotifier()

    await show_offers(callback, ShowOffers(name="Bebidas", department=True), search, notifier)

    callback.answer.assert_awaited_once()
    # The button lists its own department, the one its count counted.
    search.assert_awaited_once_with(
        SearchDiscountedProductsQuery(category="Bebidas", department=True)
    )
    assert notifier.texts == [(55, None, offer_text(offer("A")))]
    answer.assert_awaited_once_with(
        excel_prompt_text("Bebidas"), reply_markup=excel_keyboard("Bebidas", department=True)
    )


async def test_pressing_the_excel_button_sends_that_category_as_a_workbook() -> None:
    callback, _ = press()
    search = AsyncMock(return_value=[offer("A")])

    await show_excel(callback, ShowExcel(name="Bebidas", department=True), search)

    assert search.call_args.args[0].category == "Bebidas"
    assert search.call_args.args[0].department
    sent = callback.message.answer_document.call_args.args[0]
    assert sent.filename == "ofertas-bebidas.xlsx"


async def test_a_press_whose_message_is_gone_does_nothing_but_stop_the_spinner() -> None:
    callback = MagicMock()
    callback.answer = AsyncMock()
    callback.message = None
    search, notifier = AsyncMock(), FakeNotifier()

    await show_offers(callback, ShowOffers(name="Bebidas"), search, notifier)

    callback.answer.assert_awaited_once()
    search.assert_not_called()
