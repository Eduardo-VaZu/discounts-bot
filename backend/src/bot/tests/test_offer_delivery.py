from decimal import Decimal

from src.bot.messages import offer_text
from src.bot.offer_delivery import biggest_drops, send_offer
from src.bot.tests.fake_notifier import FakeNotifier
from src.use_cases.products import ProductContract
from src.use_cases.products.sync_products import PriceChange

TV = ProductContract(
    store="tienda",
    name="TV 55",
    category="Tecnologia/Televisores",
    url="https://example.com/tv",
    price=Decimal("90"),
    list_price=Decimal("120"),
    image_url="https://img/tv.jpg",
    cart_url="https://example.com/cart",
)


async def test_a_product_goes_as_one_text_message() -> None:
    notifier = FakeNotifier()

    sent = await send_offer(notifier, -100, 7, TV)

    assert notifier.texts == [(-100, 7, offer_text(TV))]
    assert sent == (20, offer_text(TV))


async def test_the_picture_of_the_product_goes_with_the_message_to_be_its_preview() -> None:
    notifier = FakeNotifier()

    await send_offer(notifier, -100, 7, TV)

    assert notifier.images == ["https://img/tv.jpg"]


async def test_a_product_without_a_picture_sends_no_image() -> None:
    notifier = FakeNotifier()

    await send_offer(notifier, -100, 7, TV.model_copy(update={"image_url": None}))

    assert notifier.images == [None]


async def test_a_chat_with_no_thread_gets_the_message_itself() -> None:
    notifier = FakeNotifier()

    await send_offer(notifier, 5, None, TV)

    assert notifier.texts[0][:2] == (5, None)


async def test_an_offer_telegram_refuses_is_not_delivered() -> None:
    assert await send_offer(FakeNotifier(texts_delivered=False), 5, None, TV) is None


async def test_a_price_drop_strikes_the_price_it_had_before() -> None:
    notifier = FakeNotifier()

    await send_offer(notifier, 5, None, TV, Decimal("100"))

    assert "<s>S/ 100</s>" in notifier.texts[0][2]


def change(old: str, new: str) -> PriceChange:
    product = TV.model_copy(update={"price": Decimal(new)})
    return PriceChange(product=product, old_price=Decimal(old), sku="1")


def test_the_biggest_drops_come_first_and_rises_and_cents_are_left_out() -> None:
    small, big, rise, cents = (
        change("100", "95"),
        change("100", "50"),
        change("100", "120"),
        change("100", "99.9"),
    )

    assert biggest_drops([small, rise, big, cents]) == [big, small]
