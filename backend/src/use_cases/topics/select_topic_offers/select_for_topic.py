from collections import Counter
from collections.abc import Sequence
from datetime import timedelta

from src.persistency.models import Topic
from src.persistency.repositories.sent_offer import PublishedPrice
from src.persistency.transactions import Repositories
from src.use_cases.products import ProductContract, percent_off
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.select_topic_offers.exceptional import is_exceptional
from src.use_cases.topics.select_topic_offers.select_topic_offers_contract import (
    OfferPrice,
    TopicOffers,
)
from src.use_cases.topics.select_topic_offers.topic_matcher import topic_takes

# What counts against a topic's max_per_hour. Under an hour on purpose: a digest is recorded some
# seconds after the hour, and would still count against the digest of the next one.
CAP_WINDOW = timedelta(minutes=50)
# The exceptional offers a topic publishes on their own in that time; the digest takes the rest.
ALONE_PER_HOUR = 5
# The offers of one store in a digest while the others have some to show: with the biggest discounts
# alone, one store fills it for hours.
PER_STORE = 8


async def select_for_topic(
    repositories: Repositories,
    topic: Topic,
    products: Sequence[ScrapedProduct],
    record_lows: frozenset[tuple[str, str]] = frozenset(),
    alone: bool = False,
) -> TopicOffers | None:
    """What the topic should publish now out of these products; None when nothing is new. A
    product comes back only when its price falls below the one the topic last showed, or, if that
    offer ended, when it is back at that price. `alone` picks only the exceptional offers, which
    go out even when the topic is full, with a limit of their own. It only reads: the offers are
    recorded once they are delivered (see MarkOffersPublishedHandler)."""
    matching = [p for p in products if topic_takes(topic, p) and (not alone or is_exceptional(p))]
    published = await published_prices(repositories, topic, matching)
    # An ended offer comes back when the product is at its old price again, not before.
    fresh = [
        p
        for p in matching
        if (last := published.get((p.store, p.sku))) is None
        or p.price < last.price
        or (last.ended and p.price <= last.price)
    ]
    if not fresh:
        return None
    # The cap is for the hour, so a later batch gets only what an earlier one left. What it holds
    # back stays unpublished and is selected again once the hour has passed.
    limit = ALONE_PER_HOUR if alone else topic.max_per_hour
    left = limit - await repositories.sent_offers.count_since(topic.id, CAP_WINDOW, alone)
    fresh.sort(key=lambda p: percent_off(p.list_price, p.price), reverse=True)
    shown = spread(fresh, max(left, 0))
    if not shown:
        return None
    return TopicOffers(
        topic_id=topic.id,
        topic_name=topic.name,
        chat_id=topic.chat_id,
        thread_id=topic.thread_id,
        products=[
            ProductContract(**p.model_dump(), record_low=(p.store, p.sku) in record_lows)
            for p in shown
        ],
        prices=[
            OfferPrice(
                store=p.store,
                sku=p.sku,
                price=p.price,
                percent=percent_off(p.list_price, p.price),
            )
            for p in shown
        ],
    )


def spread(offers: Sequence[ScrapedProduct], count: int) -> list[ScrapedProduct]:
    """The first `count` offers with at most PER_STORE of each store; the places nobody else takes
    go to the next ones. The offers come and go by discount."""
    of_store = Counter[str]()
    first: list[int] = []
    rest: list[int] = []
    for index, offer in enumerate(offers):
        of_store[offer.store] += 1
        (first if of_store[offer.store] <= PER_STORE else rest).append(index)
    return [offers[index] for index in sorted((first + rest)[:count])]


async def published_prices(
    repositories: Repositories, topic: Topic, products: Sequence[ScrapedProduct]
) -> dict[tuple[str, str], PublishedPrice]:
    """What the topic already showed of these products, by (store, sku)."""
    published: dict[tuple[str, str], PublishedPrice] = {}
    for store in {p.store for p in products}:
        skus = [p.sku for p in products if p.store == store]
        for sku, price in (
            await repositories.sent_offers.find_prices(topic.id, store, skus)
        ).items():
            published[(store, sku)] = price
    return published
