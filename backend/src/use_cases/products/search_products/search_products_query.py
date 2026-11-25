from dataclasses import dataclass


@dataclass(frozen=True)
class SearchProductsQuery:
    text: str
    limit: int = 10
