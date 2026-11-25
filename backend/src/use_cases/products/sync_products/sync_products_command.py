from collections.abc import Sequence
from dataclasses import dataclass

from src.use_cases.products.sync_products.sync_products_contract import ScrapedProduct


@dataclass(frozen=True)
class SyncProductsCommand:
    products: Sequence[ScrapedProduct]
