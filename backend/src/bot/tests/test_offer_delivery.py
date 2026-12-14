from decimal import Decimal

from src.bot.messages import offer_text, photo_buttons, photo_caption
from src.bot.offer_delivery import biggest_drops, send_offer
from src.bot.tests.fake_notifier import FakeNotifier
from src.use_cases.products import ProductContract
from src.use_cases.products.sync_products import PriceChange

TV = ProductContract(
    store="tienda",
    name="TV 55",
    category="Tecnologia/Televisores",
    url="https://example.com/1",
    price=Decimal("90"),
    list_price=Decimal("120"),
    image_url="https://img/tv.jpg",
)


def change(name: str, old: str, new: str) -> PriceChange:
    return PriceChange(
        product=TV.model_copy(update={"name": name, "price": Decimal(new)}), old_price=Decimal(old)
    )


async def test_a_product_with_a_picture_goes_as_a_photo_with_caption_and_buttons() -> None:
    notifier = FakeNotifier()

    sent = await send_offer(notifier, -100, 7, TV)

    assert notifier.photos == [
        (-100, 7, "https://img/tv.jpg", photo_caption(TV), photo_buttons(TV))
    ]
    assert notifier.texts == []
    assert sent == (10, photo_caption(TV))


async def test_a_chat_with_no_thread_gets_the_message_in_the_chat_itself() -> None:
    notifier = FakeNotifier()

    await send_offer(notifier, 5, None, TV)

    assert notifier.photos[0][:2] == (5, None)


async def test_a_product_with_no_picture_goes_as_a_text_with_its_links() -> None:
    notifier = FakeNotifier()
    bare = TV.model_copy(update={"image_url": None})

    sent = await send_offer(notifier, -100, 7, bare)

    assert notifier.photos == []
    assert notifier.texts == [(-100, 7, offer_text(bare))]
    assert sent == (20, offer_text(bare))


async def test_a_photo_telegram_refuses_falls_back_to_the_text() -> None:
    notifier = FakeNotifier(photos_delivered=False)

    sent = await send_offer(notifier, -100, 7, TV)

    assert notifier.texts == [(-100, 7, offer_text(TV))]
    assert sent == (20, offer_text(TV))


async def test_an_offer_whose_photo_and_text_are_both_refused_is_not_delivered() -> None:
    notifier = FakeNotifier(photos_delivered=False, texts_delivered=False)

    assert await send_offer(notifier, -100, 7, TV) is None


async def test_the_price_before_is_the_one_shown_struck() -> None:
    notifier = FakeNotifier()

    await send_offer(notifier, -100, 7, TV, Decimal("100"))

    assert notifier.photos[0][3] == photo_caption(TV, Decimal("100"))
    assert "<s>S/ 100</s>" in notifier.photos[0][3]


def test_the_biggest_drops_come_first_and_rises_and_cents_are_left_out() -> None:
    changes = [
        change("small", "100", "95"),
        change("big", "100", "50"),
        change("rise", "80", "90"),
        change("cents", "2.20", "2.19"),
    ]

    assert [c.product.name for c in biggest_drops(changes)] == ["big", "small"]
