"""When a topic published an offer: the time the hourly cap and the hourly report count from."""

import asyncio
from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import UUID

import pytest
from sqlmodel import col, delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src import worker
from src.config import get_engine
from src.notifications import Notifier
from src.persistency.models import SentOffer, Topic
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.dependencies import (
    create_topic_handler,
    mark_offers_published_handler,
    select_topic_offers_handler,
)
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.select_topic_offers import OfferPrice, SelectTopicOffersCommand


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))  # the sent offers go with them: ON DELETE CASCADE
        await s.commit()
        yield s


async def topic_id(session: AsyncSession) -> UUID:
    await create_topic_handler(session).handle(
        CreateTopicCommand(
            chat_id=-1001234567890,
            thread_id=11,
            name="t",
            min_percent=1,
            max_percent=99,
            categories=(),
        )
    )
    return (await session.exec(select(Topic))).one().id


async def publish(session: AsyncSession, topic: UUID, price: str) -> None:
    offer = OfferPrice(store="plazavea", sku="a", price=Decimal(price), message_id=501)
    await mark_offers_published_handler(session).handle(
        MarkOffersPublishedCommand(topic_id=topic, prices=[offer])
    )


async def test_a_published_offer_is_stamped_with_the_time_it_was_published(
    session: AsyncSession,
) -> None:
    await publish(session, await topic_id(session), "10")

    row = (await session.exec(select(SentOffer))).one()

    assert row.sent_at is not None


async def test_publishing_the_offer_again_at_a_lower_price_moves_its_time_forward(
    session: AsyncSession,
) -> None:
    topic = await topic_id(session)
    await publish(session, topic, "10")
    first = (await session.exec(select(SentOffer))).one().sent_at
    await asyncio.sleep(0.05)

    await publish(session, topic, "8")
    second = (await session.exec(select(SentOffer).execution_options(populate_existing=True))).one()

    assert first is not None and second.sent_at is not None
    assert second.sent_at > first


async def test_a_row_saved_before_the_column_has_no_time(session: AsyncSession) -> None:
    topic = await topic_id(session)
    session.add(SentOffer(topic_id=topic, store="plazavea", sku="old", price=Decimal(5)))
    await session.commit()

    row = (await session.exec(select(SentOffer))).one()

    assert row.sent_at is None


class DiesOnThirdSend(Notifier):
    """Telegram accepts two messages and then the process dies, as a restart would."""

    def __init__(self) -> None:
        self.sent = 0

    async def subscribers(self) -> list[int]:
        return []

    async def notify_topic(
        self, chat_id: int, thread_id: int | None, text: str, image_url: str | None = None
    ) -> int | None:
        self.sent += 1
        if self.sent == 3:
            raise RuntimeError("the worker was stopped")
        return 900 + self.sent

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        return True


async def test_a_batch_cut_in_the_middle_keeps_what_was_sent_and_resends_only_the_rest(
    session: AsyncSession,
) -> None:
    await topic_id(session)
    products = [
        ScrapedProduct(
            store="plazavea",
            sku=sku,
            name=f"Laptop {sku}",
            url=f"https://example.com/{sku}",
            category="Tecnologia",
            price=Decimal(10),
            list_price=Decimal(100),
        )
        for sku in ("a", "b", "c")
    ]
    [offers] = await select_topic_offers_handler(session).handle(
        SelectTopicOffersCommand(products=products)
    )
    assert len(offers.products) == 3

    with pytest.raises(RuntimeError):
        await worker.publish_topic_offers(DiesOnThirdSend(), (), offers)

    # The two accepted messages were recorded before the third send died.
    rows = (await session.exec(select(SentOffer).order_by(col(SentOffer.sku)))).all()
    assert [(r.sku, r.message_id) for r in rows] == [("a", 901), ("b", 902)]
    [again] = await select_topic_offers_handler(session).handle(
        SelectTopicOffersCommand(products=products)
    )
    assert [p.url for p in again.products] == ["https://example.com/c"]
