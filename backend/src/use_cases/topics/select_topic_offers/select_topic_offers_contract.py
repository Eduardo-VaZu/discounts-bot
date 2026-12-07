from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from src.use_cases.products import ProductContract


class OfferPrice(BaseModel):
    """The price an offer has, by (store, sku): what a topic records once it published it."""

    store: str
    sku: str
    price: Decimal


class TopicOffers(BaseModel):
    """What to publish now in one topic: the biggest discounts first."""

    topic_id: UUID
    chat_id: int
    thread_id: int
    products: list[ProductContract]
    prices: list[OfferPrice]
