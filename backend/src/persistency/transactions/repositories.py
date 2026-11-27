from dataclasses import dataclass

from src.persistency.repositories.product.product_repository import ProductRepository
from src.persistency.repositories.subscriber.subscriber_repository import SubscriberRepository


@dataclass(frozen=True)
class Repositories:
    # A new repository is one more field, never a second unit of work.
    products: ProductRepository
    subscribers: SubscriberRepository
