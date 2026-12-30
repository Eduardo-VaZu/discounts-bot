from decimal import Decimal

from pydantic import BaseModel


class TopicContract(BaseModel):
    """A topic as the bot lists it: where it is and what it shows."""

    chat_id: int
    thread_id: int
    name: str
    min_percent: int
    max_percent: int
    # Over the first and up to the second; None: no limit.
    above_price: Decimal = Decimal(0)
    max_price: Decimal | None = None
    categories: list[str]
    enabled: bool
