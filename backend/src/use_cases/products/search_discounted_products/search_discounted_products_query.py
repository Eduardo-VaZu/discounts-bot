from dataclasses import dataclass


@dataclass(frozen=True)
class SearchDiscountedProductsQuery:
    category: str
    limit: int = 10
