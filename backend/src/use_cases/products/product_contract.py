from decimal import Decimal

from pydantic import BaseModel


class ProductContract(BaseModel):
    """A product as the bot and the notifications show it."""

    store: str
    name: str
    category: str
    url: str
    price: Decimal
    list_price: Decimal
    image_url: str | None = None
    cart_url: str | None = None
    # The price is the lowest the bot has ever seen for this product.
    record_low: bool = False
