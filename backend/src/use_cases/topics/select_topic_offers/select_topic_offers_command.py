from collections.abc import Sequence
from dataclasses import dataclass

from src.use_cases.products.sync_products import ScrapedProduct


@dataclass(frozen=True)
class SelectTopicOffersCommand:
    products: Sequence[ScrapedProduct]
