from decimal import Decimal
from io import BytesIO
from unittest.mock import AsyncMock

from aiogram.types import BufferedInputFile
from openpyxl import load_workbook

from src.bot.keyboards import excel_keyboard
from src.bot.messages import (
    excel_prompt_text,
    no_offers_in_category_text,
    no_offers_saved_text,
    offer_text,
    photo_buttons,
    photo_caption,
)
from src.bot.telegram_router import excel, offers
from src.bot.tests.fake_notifier import FakeNotifier
from src.use_cases.products import ProductContract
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


def command_in(chat_id: int = 55, thread_id: int | None = None) -> AsyncMock:
    """A message of a chat; a thread id makes it a message of a topic."""
    message = AsyncMock()
    message.chat.id = chat_id
    message.is_topic_message = thread_id is not None
    message.message_thread_id = thread_id
    return message


async def test_every_offer_goes_as_its_own_message_and_the_excel_is_offered_after() -> None:
    message, command, search, notifier = command_in(), AsyncMock(), AsyncMock(), FakeNotifier()
    command.args = "bebidas"
    found = [offer("A"), offer("B")]
    search.return_value = found

    await offers(message, command, search, notifier)

    search.assert_awaited_once_with(SearchDiscountedProductsQuery(category="bebidas"))
    assert notifier.texts == [(55, None, offer_text(p)) for p in found]
    # The Excel of the category the offers came from, one tap away, after the last offer.
    message.answer.assert_awaited_once_with(
        excel_prompt_text("bebidas"), reply_markup=excel_keyboard("bebidas")
    )


async def test_an_offer_with_a_picture_goes_as_a_photo_with_buttons() -> None:
    message, command, search, notifier = command_in(), AsyncMock(), AsyncMock(), FakeNotifier()
    command.args = "bebidas"
    pictured = offer("A").model_copy(update={"image_url": "https://img/a.jpg"})
    search.return_value = [pictured]

    await offers(message, command, search, notifier)

    assert notifier.photos == [
        (55, None, "https://img/a.jpg", photo_caption(pictured), photo_buttons(pictured))
    ]
    assert notifier.texts == []


async def test_in_a_topic_the_offers_answer_in_that_topic() -> None:
    message, command, search, notifier = (
        command_in(thread_id=9),
        AsyncMock(),
        AsyncMock(),
        FakeNotifier(),
    )
    command.args = "bebidas"
    search.return_value = [offer("A")]

    await offers(message, command, search, notifier)

    assert notifier.texts[0][:2] == (55, 9)


async def test_no_offers_says_so_and_sends_no_excel_button() -> None:
    message, command, search, notifier = command_in(), AsyncMock(), AsyncMock(), FakeNotifier()
    command.args = "nada"
    search.return_value = []

    await offers(message, command, search, notifier)

    message.answer.assert_awaited_once_with(no_offers_in_category_text())
    assert notifier.texts == [] and notifier.photos == []


async def test_excel_sends_every_offer_as_a_workbook() -> None:
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = None
    search.return_value = [offer("A"), offer("B")]

    await excel(message, command, search)

    assert search.call_args.args[0].category == ""
    sent = message.answer_document.call_args.args[0]
    assert isinstance(sent, BufferedInputFile)
    assert sent.filename == "ofertas.xlsx"
    assert load_workbook(BytesIO(sent.data)).worksheets[0].max_row == 3


async def test_excel_with_no_offers_says_so_instead_of_sending_an_empty_file() -> None:
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = None
    search.return_value = []

    await excel(message, command, search)

    message.answer_document.assert_not_called()
    assert message.answer.call_args.args[0] == no_offers_saved_text()


async def test_excel_with_a_category_sends_only_that_category() -> None:
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = "bebidas"
    search.return_value = [offer("A")]

    await excel(message, command, search)

    assert search.call_args.args[0].category == "bebidas"
    assert message.answer_document.call_args.args[0].filename == "ofertas-bebidas.xlsx"
