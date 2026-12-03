from dataclasses import dataclass

from src.persistency.repositories.product.product_repository import ProductRepository
from src.persistency.repositories.sent_offer.sent_offer_repository import SentOfferRepository
from src.persistency.repositories.subscriber.subscriber_repository import SubscriberRepository
from src.persistency.repositories.topic.topic_repository import TopicRepository


@dataclass(frozen=True)
class Repositories:
    # A new repository is one more field, never a second unit of work.
    products: ProductRepository
    subscribers: SubscriberRepository
    topics: TopicRepository
    sent_offers: SentOfferRepository
