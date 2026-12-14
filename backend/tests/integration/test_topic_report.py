"""The hourly report of a topic: what it published in the last hour, by the database clock."""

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
    mark_offers_published_handler,
    report_topics_handler,
    update_topic_handler,
)
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.report_topics import ReportTopicsQuery, TopicReport
from src.use_cases.topics.select_topic_offers import OfferPrice
from src.use_cases.topics.update_topic import UpdateTopicCommand

CHAT = -1001234567890


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))  # the sent offers go with them: ON DELETE CASCADE
        await s.commit()
        yield s


async def make_topic(session: AsyncSession, thread_id: int = 11) -> UUID:
    await create_topic_handler(session).handle(
        CreateTopicCommand(
            chat_id=CHAT,
            thread_id=thread_id,
            name="t",
            min_percent=1,
            max_percent=99,
            categories=(),
        )
    )
    return (await session.exec(select(Topic).where(col(Topic.thread_id) == thread_id))).one().id


def offer(sku: str, percent: int | None) -> OfferPrice:
    return OfferPrice(
        store="plazavea",
        sku=sku,
        price=Decimal(10),
        message_id=int(sku.strip("s") or 0) + 500,
        block=f"block {sku}",
        percent=percent,
    )


async def publish(session: AsyncSession, topic: UUID, *offers: OfferPrice) -> None:
    await mark_offers_published_handler(session).handle(
        MarkOffersPublishedCommand(topic_id=topic, prices=offers)
    )


async def report(session: AsyncSession) -> list[TopicReport]:
    return await report_topics_handler(session).handle(ReportTopicsQuery())


async def age(session: AsyncSession, sku: str, hours: int) -> None:
    await session.exec(
        update(SentOffer)
        .where(col(SentOffer.sku) == sku)
        .values(sent_at=col(SentOffer.sent_at) - timedelta(hours=hours))
    )
    await session.commit()


async def test_the_report_counts_what_was_published_and_keeps_the_five_best(
    session: AsyncSession,
) -> None:
    topic = await make_topic(session)
    await publish(session, topic, *[offer(f"s{n}", 50 + n) for n in range(1, 8)])

    [got] = await report(session)

    assert (got.chat_id, got.thread_id, got.published, got.ended) == (CHAT, 11, 7, 0)
    assert got.best == [f"block s{n}" for n in (7, 6, 5, 4, 3)]  # 57% down to 53%


async def test_an_offer_published_more_than_an_hour_ago_is_not_in_the_report(
    session: AsyncSession,
) -> None:
    topic = await make_topic(session)
    await publish(session, topic, offer("s1", 60), offer("s2", 70))
    await age(session, "s2", hours=2)

    [got] = await report(session)

    assert got.published == 1
    assert got.best == ["block s1"]


async def test_the_report_counts_the_offers_that_ended(session: AsyncSession) -> None:
    topic = await make_topic(session)
    await publish(session, topic, offer("s1", 60), offer("s2", 70))
    await session.exec(update(SentOffer).where(col(SentOffer.sku) == "s2").values(ended=True))
    await session.commit()

    [got] = await report(session)

    assert (got.published, got.ended) == (2, 1)


async def test_an_offer_with_no_percent_goes_last_among_the_best(session: AsyncSession) -> None:
    topic = await make_topic(session)
    await publish(session, topic, offer("s1", None), offer("s2", 40))

    [got] = await report(session)

    assert got.best == ["block s2", "block s1"]


async def test_a_topic_that_published_nothing_in_the_hour_gets_no_report(
    session: AsyncSession,
) -> None:
    topic = await make_topic(session)
    await publish(session, topic, offer("s1", 60))
    await age(session, "s1", hours=2)

    assert await report(session) == []


async def test_an_offer_with_no_time_is_not_in_the_report(session: AsyncSession) -> None:
    topic = await make_topic(session)
    await publish(session, topic, offer("s1", 60))
    await session.exec(update(SentOffer).values(sent_at=None))  # as saved before story 2
    await session.commit()

    assert await report(session) == []


async def test_a_paused_topic_gets_no_report(session: AsyncSession) -> None:
    topic = await make_topic(session)
    await publish(session, topic, offer("s1", 60))
    await update_topic_handler(session).handle(
        UpdateTopicCommand(chat_id=CHAT, thread_id=11, enabled=False)
    )

    assert await report(session) == []


async def test_each_topic_gets_its_own_report(session: AsyncSession) -> None:
    first, second = await make_topic(session, 11), await make_topic(session, 12)
    await publish(session, first, offer("s1", 60))
    await publish(session, second, offer("s2", 70), offer("s3", 80))

    got = {r.thread_id: r.published for r in await report(session)}

    assert got == {11: 1, 12: 2}
