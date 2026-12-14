from collections.abc import Sequence
from dataclasses import dataclass

from src.use_cases.products.sync_products import ScrapedProduct


@dataclass(frozen=True)
class SelectTopicOffersCommand:
    products: Sequence[ScrapedProduct]
    # (store, sku) of the products whose price is the lowest ever seen.
    record_lows: frozenset[tuple[str, str]] = frozenset()
