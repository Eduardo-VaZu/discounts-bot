from collections.abc import Sequence
from decimal import Decimal

from src.persistency.models import Topic
from src.persistency.transactions import Repositories
from src.use_cases.products import ProductContract, percent_off
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.select_topic_offers.select_topic_offers_contract import (
    OfferPrice,
    TopicOffers,
)
from src.use_cases.topics.select_topic_offers.topic_matcher import topic_takes

# Each offer is its own message, paced by the notifier, so a batch is capped to keep a topic from
# flooding the group and holding up the scraping. The offers a topic does not get now stay
# unpublished, so the next round sends them. The hourly cap of a topic replaces this one.
TOPIC_OFFERS_PER_BATCH = 8


async def select_for_topic(
    repositories: Repositories,
    topic: Topic,
    products: Sequence[ScrapedProduct],
    record_lows: frozenset[tuple[str, str]] = frozenset(),
) -> TopicOffers | None:
    """What the topic should publish now out of these products; None when nothing is new. A
    product comes back only when its price falls below the one the topic last showed. It only
    reads: the offers are recorded once they are delivered (see MarkOffersPublishedHandler)."""
    matching = [p for p in products if topic_takes(topic, p)]
    published = await published_prices(repositories, topic, matching)
    fresh = [
        p for p in matching if (last := published.get((p.store, p.sku))) is None or p.price < last
    ]
    fresh.sort(key=lambda p: percent_off(p.list_price, p.price), reverse=True)
    shown = fresh[:TOPIC_OFFERS_PER_BATCH]
    if not shown:
        return None
    return TopicOffers(
        topic_id=topic.id,
        chat_id=topic.chat_id,
        thread_id=topic.thread_id,
        products=[
            ProductContract(**p.model_dump(), record_low=(p.store, p.sku) in record_lows)
            for p in shown
        ],
        prices=[OfferPrice(store=p.store, sku=p.sku, price=p.price) for p in shown],
    )


async def published_prices(
    repositories: Repositories, topic: Topic, products: Sequence[ScrapedProduct]
) -> dict[tuple[str, str], Decimal]:
    """What the topic already showed of these products, by (store, sku)."""
    published: dict[tuple[str, str], Decimal] = {}
    for store in {p.store for p in products}:
        skus = [p.sku for p in products if p.store == store]
        for sku, price in (
            await repositories.sent_offers.find_prices(topic.id, store, skus)
        ).items():
            published[(store, sku)] = price
    return published
