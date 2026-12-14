from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from src.use_cases.products import ProductContract


class OfferPrice(BaseModel):
    """The price an offer has, by (store, sku): what a topic records once it published it, with
    where it went (the message and its place in it) and what it said, once it is known."""

    store: str
    sku: str
    price: Decimal
    message_id: int | None = None
    position: int = 0
    block: str | None = None
    # The discount, as the bot shows it, for the hourly report.
    percent: int | None = None


class TopicOffers(BaseModel):
    """What to publish now in one topic: the biggest discounts first."""

    topic_id: UUID
    chat_id: int
    thread_id: int
    products: list[ProductContract]
    prices: list[OfferPrice]
