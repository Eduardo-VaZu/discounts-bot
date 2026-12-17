import asyncio
from decimal import Decimal
from io import BytesIO
from unittest.mock import AsyncMock

import pytest
from aiogram.types import BufferedInputFile
from openpyxl import load_workbook

from src.bot import telegram_router
from src.bot.keyboards import excel_keyboard
from src.bot.messages import (
    excel_busy_text,
    excel_cut_text,
    excel_prompt_text,
    no_offers_in_category_text,
    no_offers_saved_text,
    offer_text,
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
    assert notifier.texts == []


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


async def test_excel_asks_for_one_more_offer_than_it_can_hold_to_know_if_it_cut_the_list(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(telegram_router, "EXCEL_MAX_OFFERS", 3)
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = None
    search.return_value = [offer("A")]

    await excel(message, command, search)

    assert search.call_args.args[0].limit == 4


async def test_an_export_over_the_limit_is_cut_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(telegram_router, "EXCEL_MAX_OFFERS", 3)
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = None
    search.return_value = [offer(n) for n in "ABCD"]

    await excel(message, command, search)

    sent = message.answer_document.call_args.args[0]
    assert load_workbook(BytesIO(sent.data)).worksheets[0].max_row == 4  # the header and 3 offers
    assert message.answer_document.call_args.kwargs["caption"] == excel_cut_text(3)


async def test_an_export_that_fits_has_no_caption(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(telegram_router, "EXCEL_MAX_OFFERS", 3)
    message, command, search = AsyncMock(), AsyncMock(), AsyncMock()
    command.args = None
    search.return_value = [offer(n) for n in "ABC"]

    await excel(message, command, search)

    assert "caption" not in message.answer_document.call_args.kwargs


async def test_a_chat_has_one_export_at_a_time() -> None:
    gate = asyncio.Event()

    async def slow_search(_query: object) -> list[ProductContract]:
        await gate.wait()
        return [offer("A")]

    first, second = AsyncMock(), AsyncMock()
    first.chat.id = second.chat.id = 55
    command = AsyncMock()
    command.args = None

    running = asyncio.create_task(excel(first, command, slow_search))
    await asyncio.sleep(0)
    await excel(second, command, slow_search)
    gate.set()
    await running

    second.answer.assert_awaited_once_with(excel_busy_text())
    second.answer_document.assert_not_called()
    first.answer_document.assert_awaited_once()


async def test_a_failed_export_does_not_keep_the_chat_locked() -> None:
    message, command = AsyncMock(), AsyncMock()
    message.chat.id = 56
    command.args = None
    failing = AsyncMock(side_effect=RuntimeError("database down"))

    with pytest.raises(RuntimeError):
        await excel(message, command, failing)
    await excel(message, command, AsyncMock(return_value=[offer("A")]))

    message.answer_document.assert_awaited_once()
