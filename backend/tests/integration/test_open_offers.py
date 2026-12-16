"""Which published offers are still open to end: the skus the worker re-reads each round."""

from collections.abc import AsyncIterator
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlmodel import col, delete, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import SentOffer, Topic
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.dependencies import (
    create_topic_handler,
    list_open_offers_handler,
    mark_offers_published_handler,
)
from src.use_cases.topics.list_open_offers import ListOpenOffersQuery
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.select_topic_offers import OfferPrice


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))  # the sent offers go with them: ON DELETE CASCADE
        await s.commit()
        yield s


async def new_topic(session: AsyncSession, thread_id: int) -> UUID:
    await create_topic_handler(session).handle(
        CreateTopicCommand(
            chat_id=-1001234567890,
            thread_id=thread_id,
            name=f"t{thread_id}",
            min_percent=1,
            max_percent=99,
            categories=(),
        )
    )
    return (await session.exec(select(Topic).where(Topic.thread_id == thread_id))).one().id


def sent(sku: str, store: str = "oechsle", message_id: int | None = 500) -> OfferPrice:
    return OfferPrice(
        store=store, sku=sku, price=Decimal(10), message_id=message_id, block=f"block {sku}"
    )


async def publish(session: AsyncSession, topic: UUID, *offers: OfferPrice) -> None:
    await mark_offers_published_handler(session).handle(
        MarkOffersPublishedCommand(topic_id=topic, prices=offers)
    )
    await session.commit()  # the read below opens its own session


async def open_offers() -> dict[str, list[str]]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        found = await list_open_offers_handler(s).handle(ListOpenOffersQuery())
    return {store: sorted(skus) for store, skus in found.items()}


async def test_an_open_offer_with_a_message_is_listed_by_store(session: AsyncSession) -> None:
    topic = await new_topic(session, 1)
    await publish(session, topic, sent("a"), sent("b", store="promart"))

    assert await open_offers() == {"oechsle": ["a"], "promart": ["b"]}


async def test_an_ended_offer_is_not_listed(session: AsyncSession) -> None:
    topic = await new_topic(session, 1)
    await publish(session, topic, sent("a"), sent("b"))
    await session.exec(update(SentOffer).where(col(SentOffer.sku) == "a").values(ended=True))
    await session.commit()

    assert await open_offers() == {"oechsle": ["b"]}


async def test_an_offer_with_no_message_is_not_listed(session: AsyncSession) -> None:
    topic = await new_topic(session, 1)
    await publish(session, topic, sent("a", message_id=None))

    assert await open_offers() == {}


async def test_an_offer_older_than_the_window_or_with_no_time_is_not_listed(
    session: AsyncSession,
) -> None:
    topic = await new_topic(session, 1)
    await publish(session, topic, sent("fresh"), sent("old"), sent("untimed"))
    await session.exec(
        update(SentOffer)
        .where(col(SentOffer.sku) == "old")
        .values(sent_at=col(SentOffer.sent_at) - timedelta(days=8))
    )
    await session.exec(
        update(SentOffer).where(col(SentOffer.sku) == "untimed").values(sent_at=None)
    )
    await session.commit()

    assert await open_offers() == {"oechsle": ["fresh"]}


async def test_a_sku_published_in_two_topics_is_listed_once(session: AsyncSession) -> None:
    await publish(session, await new_topic(session, 1), sent("a"))
    await publish(session, await new_topic(session, 2), sent("a"))

    assert await open_offers() == {"oechsle": ["a"]}
