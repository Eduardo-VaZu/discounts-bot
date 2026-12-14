"""What a topic remembers of the messages it published, and which of them an offer that went
back up ends."""

from collections.abc import AsyncIterator
from decimal import Decimal
from uuid import UUID

import pytest
from sqlmodel import delete, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Topic
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.dependencies import (
    create_topic_handler,
    end_offers_handler,
    mark_offers_published_handler,
)
from src.use_cases.topics.end_offers import EndedBlock, EndedMessage, EndOffersCommand
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.select_topic_offers import OfferPrice

CHAT = -1001234567890


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))  # the sent offers go with them: ON DELETE CASCADE
        await s.commit()
        yield s


async def topic_id(session: AsyncSession) -> UUID:
    await create_topic_handler(session).handle(
        CreateTopicCommand(
            chat_id=CHAT, thread_id=11, name="t", min_percent=1, max_percent=99, categories=()
        )
    )
    return (await session.exec(select(Topic))).one().id


def sent(sku: str, price: str, message_id: int | None, position: int = 0) -> OfferPrice:
    return OfferPrice(
        store="plazavea",
        sku=sku,
        price=Decimal(price),
        message_id=message_id,
        position=position,
        block=f"block {sku}",
    )


async def publish(session: AsyncSession, topic: UUID, *offers: OfferPrice) -> None:
    await mark_offers_published_handler(session).handle(
        MarkOffersPublishedCommand(topic_id=topic, prices=offers)
    )


def now_costs(**prices: str) -> EndOffersCommand:
    return EndOffersCommand(
        prices={("plazavea", sku): Decimal(price) for sku, price in prices.items()}
    )


async def test_an_offer_that_went_back_up_ends_its_message(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501, 0), sent("b", "20", 501, 1))

    ended = await end_offers_handler(session).handle(now_costs(a="15"))

    assert ended == [
        EndedMessage(
            chat_id=CHAT,
            message_id=501,
            blocks=[
                EndedBlock(text="block a", ended=True),
                EndedBlock(text="block b", ended=False),
            ],
        )
    ]


async def test_an_offer_is_ended_once(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))

    first = await end_offers_handler(session).handle(now_costs(a="15"))
    second = await end_offers_handler(session).handle(now_costs(a="18"))

    assert len(first) == 1
    assert second == []


async def test_a_price_that_is_not_above_the_published_one_ends_nothing(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))

    assert await end_offers_handler(session).handle(now_costs(a="10")) == []
    assert await end_offers_handler(session).handle(now_costs(a="5")) == []


async def test_an_offer_with_no_known_message_ends_nothing(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", None))

    assert await end_offers_handler(session).handle(now_costs(a="15")) == []


async def test_publishing_an_offer_again_makes_it_a_live_one_again(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))
    await end_offers_handler(session).handle(now_costs(a="15"))

    await publish(session, t, sent("a", "8", 502))
    ended = await end_offers_handler(session).handle(now_costs(a="12"))

    assert [m.message_id for m in ended] == [502]


async def test_a_message_with_several_ended_offers_comes_back_once(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501, 0), sent("b", "20", 501, 1))

    ended = await end_offers_handler(session).handle(now_costs(a="15", b="25"))

    assert len(ended) == 1
    assert [b.ended for b in ended[0].blocks] == [True, True]
