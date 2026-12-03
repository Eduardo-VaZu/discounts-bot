from collections.abc import Sequence
from decimal import Decimal

from src.persistency.models import Topic
from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.products import ProductContract, percent_off
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.shared import Handler
from src.use_cases.topics.select_topic_offers.select_topic_offers_command import (
    SelectTopicOffersCommand,
)
from src.use_cases.topics.select_topic_offers.select_topic_offers_contract import TopicOffers
from src.use_cases.topics.select_topic_offers.topic_matcher import topic_takes

# One Telegram message holds this many offer blocks (see bot/messages.py). The offers a topic
# does not get now stay unpublished, so the next round sends them: a topic never floods.
TOPIC_OFFERS_PER_BATCH = 8


class SelectTopicOffersHandler(Handler[SelectTopicOffersCommand, list[TopicOffers]]):
    """Picks, for each active topic, the offers of a batch it has not published yet, and
    remembers them as published. A product comes back only when its price falls below the one
    the topic last showed."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: SelectTopicOffersCommand) -> list[TopicOffers]:
        async def work(repositories: Repositories) -> list[TopicOffers]:
            selected: list[TopicOffers] = []
            for topic in await repositories.topics.find_enabled():
                matching = [p for p in message.products if topic_takes(topic, p)]
                published = await published_prices(repositories, topic, matching)
                fresh = [
                    p
                    for p in matching
                    if (last := published.get((p.store, p.sku))) is None or p.price < last
                ]
                fresh.sort(key=lambda p: percent_off(p.list_price, p.price), reverse=True)
                shown = fresh[:TOPIC_OFFERS_PER_BATCH]
                if not shown:
                    continue
                await repositories.sent_offers.upsert_prices(
                    topic.id, {(p.store, p.sku): p.price for p in shown}
                )
                selected.append(
                    TopicOffers(
                        chat_id=topic.chat_id,
                        thread_id=topic.thread_id,
                        products=[ProductContract(**p.model_dump()) for p in shown],
                    )
                )
            return selected

        return await self._unit_of_work.execute(work)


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
