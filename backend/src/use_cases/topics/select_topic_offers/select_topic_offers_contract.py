from pydantic import BaseModel

from src.use_cases.products import ProductContract


class TopicOffers(BaseModel):
    """What to publish now in one topic: the biggest discounts first."""

    chat_id: int
    thread_id: int
    products: list[ProductContract]
