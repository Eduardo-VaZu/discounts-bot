from dataclasses import dataclass


@dataclass(frozen=True)
class SearchDiscountedProductsQuery:
    category: str
    limit: int = 10
    # `category` is a whole department (the first part of the path), not text to look for.
    department: bool = False
