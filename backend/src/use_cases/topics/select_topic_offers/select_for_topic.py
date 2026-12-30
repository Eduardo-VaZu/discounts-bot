from collections.abc import Sequence
from datetime import timedelta

from src.persistency.models import Topic
from src.persistency.repositories.sent_offer import LiveOffer, PublishedPrice
from src.persistency.transactions import Repositories
from src.shared import fold
from src.use_cases.products import ProductContract, percent_off
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.select_topic_offers.select_topic_offers_contract import (
    OfferPrice,
    TopicOffers,
)
from src.use_cases.topics.select_topic_offers.topic_matcher import topic_takes

# What counts against a topic's max_per_hour.
CAP_WINDOW = timedelta(hours=1)
# Several of its articles may have one name, so only the variants of one page are a repeat.
STORES_THAT_SHARE_NAMES = frozenset({"tottus"})


async def select_for_topic(
    repositories: Repositories,
    topic: Topic,
    products: Sequence[ScrapedProduct],
    record_lows: frozenset[tuple[str, str]] = frozenset(),
) -> TopicOffers | None:
    """What the topic should publish now out of these products; None when nothing is new. A
    product comes back only when its price falls below the one the topic last showed, or, if that
    offer ended, when it is back at that price. One the topic already shows from another store is
    left out unless it is cheaper. It only reads: the offers are recorded once they are delivered
    (see MarkOffersPublishedHandler)."""
    matching = [p for p in products if topic_takes(topic, p)]
    published = await published_prices(repositories, topic, matching)
    # An ended offer comes back when the product is at its old price again, not before.
    fresh = [
        p
        for p in matching
        if (last := published.get((p.store, p.sku))) is None
        or p.price < last.price
        or (last.ended and p.price <= last.price)
    ]
    # The cap is for the hour, so a later batch gets only what an earlier one left. What it holds
    # back stays unpublished and is selected again once the hour has passed.
    left = topic.max_per_hour - await repositories.sent_offers.count_since(topic.id, CAP_WINDOW)
    if not fresh or left <= 0:
        return None
    fresh.sort(key=lambda p: percent_off(p.list_price, p.price), reverse=True)
    names = {fold(p.name) for p in fresh}
    live = await repositories.sent_offers.find_live_by_names(topic.id, list(names))
    shown = without_repeats(fresh, live)[:left]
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


def without_repeats(
    offers: Sequence[ScrapedProduct], live: Sequence[LiveOffer]
) -> list[ScrapedProduct]:
    """The offers that repeat neither a live one nor one earlier in the list. The stores of one
    group list a product under one name: another store repeats it unless it is cheaper there. A
    store repeats its own when the price is the same too: Real Plaza lists a promotion once per
    mall, and others a product under several skus."""
    shown: dict[str, list[LiveOffer]] = {}
    for o in live:
        shown.setdefault(o.name, []).append(o)
    kept: list[ScrapedProduct] = []
    for p in offers:
        offer = LiveOffer(fold(p.name), p.store, p.price, p.url)
        same_name = shown.setdefault(offer.name, [])
        if not any(is_repeat(offer, o) for o in same_name):
            same_name.append(offer)
            kept.append(p)
    return kept


def is_repeat(offer: LiveOffer, shown: LiveOffer) -> bool:
    """Whether the offer adds nothing to one already shown with the same name."""
    if offer.store != shown.store:
        return shown.price <= offer.price
    return shown.price == offer.price and (
        offer.store not in STORES_THAT_SHARE_NAMES or offer.url == shown.url
    )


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
