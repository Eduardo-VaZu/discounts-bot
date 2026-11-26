from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

from aiogram.exceptions import TelegramBadRequest

from src.bot.messages import offer_caption, offers_text
from src.bot.telegram_router import send_offers
from src.use_cases.products import ProductContract


def offer(name: str, image_url: str | None) -> ProductContract:
    return ProductContract(
        store="tienda",
        name=name,
        url="https://example.com/p",
        price=Decimal("90"),
        list_price=Decimal("120"),
        image_url=image_url,
    )


async def test_each_offer_with_an_image_goes_as_a_photo_with_its_own_caption() -> None:
    message = AsyncMock()
    a, b = offer("A", "https://img/a.jpg"), offer("B", "https://img/b.jpg")

    await send_offers(message, [a, b])

    sent = [(c.args[0], c.kwargs["caption"]) for c in message.answer_photo.call_args_list]
    assert sent == [
        ("https://img/a.jpg", offer_caption(a)),
        ("https://img/b.jpg", offer_caption(b)),
    ]
    message.answer.assert_not_called()


async def test_an_offer_without_image_goes_as_text() -> None:
    message = AsyncMock()
    bare = offer("C", None)

    await send_offers(message, [bare])

    assert message.answer.call_args.args[0] == offers_text([bare])
    message.answer_photo.assert_not_called()


async def test_a_rejected_image_costs_only_its_own_offer() -> None:
    message = AsyncMock()
    message.answer_photo.side_effect = [
        TelegramBadRequest(method=MagicMock(), message="wrong file identifier"),
        None,
    ]
    broken, fine = offer("A", "https://img/a.jpg"), offer("B", "https://img/b.jpg")

    await send_offers(message, [broken, fine])

    assert message.answer_photo.call_count == 2
    assert message.answer.call_args.args[0] == offers_text([broken])


async def test_no_offers_says_so() -> None:
    message = AsyncMock()

    await send_offers(message, [])

    assert message.answer.call_args.args[0] == offers_text([])
