from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CreateTopicCommand:
    chat_id: int
    thread_id: int
    name: str
    min_percent: int
    max_percent: int
    # Empty: every category.
    categories: tuple[str, ...] = ()
    # Over the first and up to the second; None: no limit.
    above_price: Decimal = Decimal(0)
    max_price: Decimal | None = None
