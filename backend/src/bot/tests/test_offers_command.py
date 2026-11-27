from decimal import Decimal
from io import BytesIO
from unittest.mock import AsyncMock

from aiogram.enums import ParseMode
from aiogram.types import BufferedInputFile
from openpyxl import load_workbook

from src.bot.keyboards import excel_keyboard
from src.bot.messages import no_offers_saved_text, offers_text
from src.bot.telegram_router import excel, offers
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
        image_url="https://img/a.jpg",
    )


async def test_the_offers_go_in_one_text_message_with_no_photo() -> None:
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = "bebidas"
    found = [offer("A"), offer("B")]
    search.return_value = found

    await offers(message, command, search)

    search.assert_awaited_once_with(SearchDiscountedProductsQuery(category="bebidas"))
    message.answer_photo.assert_not_called()
    message.answer.assert_awaited_once()
    assert message.answer.call_args.args[0] == offers_text(found)
    assert message.answer.call_args.kwargs["parse_mode"] == ParseMode.HTML
    assert message.answer.call_args.kwargs["link_preview_options"].is_disabled is True
    # The Excel of the category the offers came from, one tap away.
    keyboard = message.answer.call_args.kwargs["reply_markup"]
    assert keyboard == excel_keyboard("bebidas")


async def test_no_offers_says_so() -> None:
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = "bebidas"
    search.return_value = []

    await offers(message, command, search)

    assert message.answer.call_args.args[0] == offers_text([])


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


async def test_no_offers_in_a_category_has_no_excel_button() -> None:
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = "nada"
    search.return_value = []

    await offers(message, command, search)

    assert message.answer.call_args.kwargs.get("reply_markup") is None


async def test_excel_with_a_category_sends_only_that_category() -> None:
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = "bebidas"
    search.return_value = [offer("A")]

    await excel(message, command, search)

    assert search.call_args.args[0].category == "bebidas"
    assert message.answer_document.call_args.args[0].filename == "ofertas-bebidas.xlsx"
