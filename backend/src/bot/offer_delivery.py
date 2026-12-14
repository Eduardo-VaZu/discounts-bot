"""How the whole bot sends an offer: a message per offer, a photo with buttons when the product
has a picture, a text when it has none or Telegram refuses the photo. The commands, the topics
and the price drops all go through here, so an offer looks the same wherever it shows."""

from collections.abc import Sequence
from decimal import Decimal

from src.bot.messages import offer_text, photo_buttons, photo_caption
from src.notifications import Notifier
from src.use_cases.products import ProductContract, percent_off
from src.use_cases.products.sync_products import PriceChange


async def send_offer(
    notifier: Notifier,
    chat_id: int,
    thread_id: int | None,
    product: ProductContract,
    before: Decimal | None = None,
) -> tuple[int, str] | None:
    """One product as one message. `thread_id` None is the chat itself; `before` is the price
    shown struck, the regular one unless told. The id of the message and what it said, or None
    when nothing was delivered."""
    if product.image_url:
        caption = photo_caption(product, before)
        message_id = await notifier.notify_topic_photo(
            chat_id, thread_id, product.image_url, caption, photo_buttons(product)
        )
        if message_id is not None:
            return message_id, caption
    text = offer_text(product, before)
    message_id = await notifier.notify_topic(chat_id, thread_id, text)
    return None if message_id is None else (message_id, text)


def biggest_drops(changes: Sequence[PriceChange]) -> list[PriceChange]:
    """The drops worth telling, the biggest percentage first: a rise is not told, and a cent less
    is noise that would show as -0%."""
    drops = [c for c in changes if percent_off(c.old_price, c.product.price) >= 1]
    return sorted(drops, key=lambda c: (c.product.price - c.old_price) / c.old_price)
