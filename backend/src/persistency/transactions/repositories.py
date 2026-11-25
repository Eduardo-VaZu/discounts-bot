from dataclasses import dataclass

from src.persistency.repositories.product.product_repository import ProductRepository


@dataclass(frozen=True)
class Repositories:
    products: ProductRepository  # a new repository is one more field, never a second unit of work
