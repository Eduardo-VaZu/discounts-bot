"""The life of a published offer: what ends it (its product costs more, or re-reads stopped finding
it), when it is flagged ended, and when its topic publishes the product again."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from sqlmodel import delete, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Product, SentOffer, Topic
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.dependencies import (
    create_topic_handler,
    end_offers_handler,
    mark_offers_ended_handler,
    mark_offers_published_handler,
    record_misses_handler,
    select_topic_offers_handler,
)
from src.use_cases.topics.end_offers import EndedBlock, EndedMessage, EndOffersCommand
from src.use_cases.topics.mark_offers_ended import MarkOffersEndedCommand
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.record_misses import RecordMissesCommand
from src.use_cases.topics.select_topic_offers import OfferPrice, SelectTopicOffersCommand

CHAT = -1001234567890


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))  # the sent offers go with them: ON DELETE CASCADE
        await s.exec(delete(Product))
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


async def now_costs(session: AsyncSession, **prices: str) -> None:
    """What the store charges now, as the round has just saved it."""
    for sku, price in prices.items():
        found = (await session.exec(select(Product).where(Product.sku == sku))).first()
        if found is None:
            session.add(
                Product(
                    store="plazavea",
                    sku=sku,
                    name=sku,
                    url="https://example.com",
                    category="c",
                    price=Decimal(price),
                    list_price=Decimal(100),
                    updated_at=datetime.now(UTC),
                )
            )
        else:
            found.price = Decimal(price)
    await session.commit()


async def to_end(session: AsyncSession, *skus: str) -> list[EndedMessage]:
    keys = [("plazavea", sku) for sku in skus] if skus else None
    return await end_offers_handler(session).handle(EndOffersCommand(keys=keys))


async def flag_ended(session: AsyncSession, message: EndedMessage) -> None:
    await mark_offers_ended_handler(session).handle(MarkOffersEndedCommand(ids=message.offer_ids))


async def misses(session: AsyncSession, seen: list[str], gone: list[str]) -> None:
    await record_misses_handler(session).handle(
        RecordMissesCommand(seen={"plazavea": seen}, gone={"plazavea": gone})
    )


async def test_an_offer_that_went_back_up_ends_its_message(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501, 0), sent("b", "20", 501, 1))
    await now_costs(session, a="15", b="20")

    ended = await to_end(session, "a")

    assert [(m.chat_id, m.message_id, m.blocks) for m in ended] == [
        (
            CHAT,
            501,
            [
                EndedBlock(store="plazavea", text="block a", ended=True),
                EndedBlock(store="plazavea", text="block b", ended=False),
            ],
        )
    ]
    assert len(ended[0].offer_ids) == 1


async def test_an_offer_stays_open_until_its_message_was_edited(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))
    await now_costs(session, a="15")

    first = await to_end(session, "a")
    retried = await to_end(session)  # the edit failed: the sweep of the next round finds it again
    await flag_ended(session, retried[0])

    assert len(first) == 1
    assert [m.message_id for m in retried] == [501]
    assert await to_end(session) == []  # flagged: it is ended once


async def test_a_price_that_is_not_above_the_published_one_ends_nothing(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))

    await now_costs(session, a="10")
    assert await to_end(session) == []
    await now_costs(session, a="5")
    assert await to_end(session) == []


async def test_an_offer_with_no_known_message_ends_nothing(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", None))
    await now_costs(session, a="15")

    assert await to_end(session) == []


async def test_only_the_offers_of_the_asked_products_end_when_keys_are_given(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501), sent("b", "10", 502))
    await now_costs(session, a="15", b="15")

    assert [m.message_id for m in await to_end(session, "b")] == [502]
    assert sorted(m.message_id for m in await to_end(session)) == [501, 502]


async def test_publishing_an_offer_again_makes_it_a_live_one_again(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))
    await now_costs(session, a="15")
    await flag_ended(session, (await to_end(session))[0])

    await publish(session, t, sent("a", "8", 502))
    await now_costs(session, a="12")
    ended = await to_end(session)

    assert [m.message_id for m in ended] == [502]


async def test_a_message_with_several_ended_offers_comes_back_once(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501, 0), sent("b", "20", 501, 1))
    await now_costs(session, a="15", b="25")

    ended = await to_end(session)

    assert len(ended) == 1
    assert [b.ended for b in ended[0].blocks] == [True, True]
    assert len(ended[0].offer_ids) == 2


async def test_an_offer_ends_when_three_rereads_in_a_row_do_not_find_its_product(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))
    await now_costs(session, a="10")

    await misses(session, [], ["a"])
    await misses(session, [], ["a"])
    assert await to_end(session) == []
    await misses(session, [], ["a"])

    assert [m.message_id for m in await to_end(session)] == [501]


async def test_a_product_found_again_starts_its_count_over(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))
    await now_costs(session, a="10")

    await misses(session, [], ["a"])
    await misses(session, [], ["a"])
    await misses(session, ["a"], [])  # read again: the two misses are forgotten
    await misses(session, [], ["a"])
    await misses(session, [], ["a"])

    assert await to_end(session) == []
    stored = (await session.exec(select(SentOffer))).one()
    assert stored.misses == 2


async def test_publishing_again_clears_the_misses(session: AsyncSession) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501))
    await misses(session, [], ["a"])

    await publish(session, t, sent("a", "8", 502))

    assert (await session.exec(select(SentOffer))).one().misses == 0


def scraped(price: str) -> ScrapedProduct:
    return ScrapedProduct(
        store="plazavea",
        sku="a",
        name="Producto a",
        url="https://example.com/a",
        category="Tecnologia",
        price=Decimal(price),
        list_price=Decimal(100),
    )


async def selected(session: AsyncSession, price: str) -> list[str]:
    batches = await select_topic_offers_handler(session).handle(
        SelectTopicOffersCommand(products=[scraped(price)])
    )
    return [price.sku for b in batches for price in b.prices]


async def test_an_ended_offer_comes_back_when_its_product_is_at_the_old_price_again(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "50", 501))
    assert await selected(session, "50") == []  # published and live: nothing new

    await now_costs(session, a="51")
    await flag_ended(session, (await to_end(session))[0])

    assert await selected(session, "51") == []  # dearer than the old offer: not an offer yet
    assert await selected(session, "50") == ["a"]  # back at the old price: it is one again


async def test_an_offer_that_is_still_live_is_not_published_again_at_the_same_price(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "50", 501))
    await now_costs(session, a="50")

    assert await selected(session, "50") == []
    stored = (await session.exec(select(SentOffer))).one()
    assert not stored.ended


async def test_an_offer_of_a_digest_ends_with_the_title_its_message_needs(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "10", 501, 0), sent("b", "20", 501, 1))
    await session.exec(update(SentOffer).values(heading="title"))
    await session.commit()
    await now_costs(session, a="15", b="20")

    [message] = await to_end(session)

    assert message.heading == "title"
    assert [(b.store, b.text, b.ended) for b in message.blocks] == [
        ("plazavea", "block a", True),
        ("plazavea", "block b", False),
    ]


async def test_an_offer_of_a_digest_published_again_alone_has_no_title(
    session: AsyncSession,
) -> None:
    t = await topic_id(session)
    await publish(session, t, sent("a", "12", 501))
    await session.exec(update(SentOffer).values(heading="title"))
    await session.commit()
    await publish(session, t, sent("a", "10", 502))
    await now_costs(session, a="15")

    [message] = await to_end(session)

    assert message.heading is None
