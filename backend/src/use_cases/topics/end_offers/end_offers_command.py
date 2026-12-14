from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class EndOffersCommand:
    # What each (store, sku) costs now: the products whose price just went up.
    prices: Mapping[tuple[str, str], Decimal]
