"""The topics use cases against <DB_NAME>_test: what a topic is configured to show, and which
offers of a batch each topic gets, once."""

from collections.abc import AsyncIterator
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import col, delete, update
from sqlmodel import select as sql_select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import SentOffer, Topic
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics import TopicContract
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.delete_topic import DeleteTopicCommand
from src.use_cases.topics.dependencies import (
    create_topic_handler,
    delete_topic_handler,
    list_topics_handler,
    mark_offers_published_handler,
    select_topic_offers_handler,
    update_topic_handler,
)
from src.use_cases.topics.list_topics import ListTopicsQuery
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.select_topic_offers import SelectTopicOffersCommand, TopicOffers
from src.use_cases.topics.update_topic import UpdateTopicCommand

CHAT = -1001234567890


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))  # the sent offers go with them: ON DELETE CASCADE
        await s.commit()
        yield s


def product(
    sku: str, price: str, list_price: str = "100", category: str = "Tecnologia/Laptops"
) -> ScrapedProduct:
    return ScrapedProduct(
        store="plazavea",
        sku=sku,
        name=f"Producto {sku}",
        url=f"https://example.com/{sku}",
        category=category,
        price=Decimal(price),
        list_price=Decimal(list_price),
    )


async def create(
    session: AsyncSession,
    thread_id: int,
    low: int = 80,
    high: int = 99,
    categories: tuple[str, ...] = (),
    chat_id: int = CHAT,
) -> TopicContract:
    command = CreateTopicCommand(
        chat_id=chat_id,
        thread_id=thread_id,
        name=f"{low} a {high}% Tema {thread_id}",
        min_percent=low,
        max_percent=high,
        categories=categories,
    )
    return await create_topic_handler(session).handle(command)


async def set_cap(session: AsyncSession, thread_id: int, cap: int) -> None:
    await session.exec(
        update(Topic).where(col(Topic.thread_id) == thread_id).values(max_per_hour=cap)
    )
    await session.commit()


async def age_published_offers(session: AsyncSession, hours: int) -> None:
    """Moves the time every offer was published back, as if that long had passed."""
    await session.exec(
        update(SentOffer).values(sent_at=col(SentOffer.sent_at) - timedelta(hours=hours))
    )
    await session.commit()


async def select_batches(session: AsyncSession, *products: ScrapedProduct) -> list[TopicOffers]:
    return await select_topic_offers_handler(session).handle(
        SelectTopicOffersCommand(products=products)
    )


async def mark(session: AsyncSession, batches: list[TopicOffers]) -> None:
    for b in batches:
        await mark_offers_published_handler(session).handle(
            MarkOffersPublishedCommand(topic_id=b.topic_id, prices=b.prices)
        )


async def select(session: AsyncSession, *products: ScrapedProduct) -> dict[int, list[str]]:
    """The names each topic (by thread) gets, in the order they are sent: delivered, so recorded."""
    batches = await select_batches(session, *products)
    await mark(session, batches)
    return {b.thread_id: [p.name for p in b.products] for b in batches}


async def test_a_created_topic_is_listed_for_its_chat_only(session: AsyncSession) -> None:
    created = await create(session, 11, categories=("tecnologia", "computo"))
    await create(session, 12, chat_id=-100999)

    assert await list_topics_handler(session).handle(ListTopicsQuery(chat_id=CHAT)) == [created]
    assert created.categories == ["tecnologia", "computo"]
    assert created.enabled


async def test_updating_a_topic_changes_only_what_is_given(session: AsyncSession) -> None:
    await create(session, 11, categories=("tecnologia",))

    updated = await update_topic_handler(session).handle(
        UpdateTopicCommand(chat_id=CHAT, thread_id=11, min_percent=70, max_percent=79)
    )

    assert updated is not None
    assert (updated.min_percent, updated.max_percent) == (70, 79)
    assert updated.categories == ["tecnologia"]
    assert updated.enabled


async def test_updating_an_unknown_topic_finds_nothing(session: AsyncSession) -> None:
    command = UpdateTopicCommand(chat_id=CHAT, thread_id=404, enabled=False)

    assert await update_topic_handler(session).handle(command) is None


async def test_deleting_a_topic_removes_it_and_says_whether_it_was_there(
    session: AsyncSession,
) -> None:
    await create(session, 11)
    delete_topic = delete_topic_handler(session)

    assert await delete_topic.handle(DeleteTopicCommand(chat_id=CHAT, thread_id=11))
    assert not await delete_topic.handle(DeleteTopicCommand(chat_id=CHAT, thread_id=11))
    assert await list_topics_handler(session).handle(ListTopicsQuery(chat_id=CHAT)) == []


async def test_a_topic_gets_the_offers_of_its_range_and_categories(session: AsyncSession) -> None:
    await create(session, 11, 80, 99, categories=("tecnologia",))
    await create(session, 12, 50, 79)

    got = await select(
        session,
        product("a", "10"),  # 90% off, technology
        product("b", "10", category="Bebidas/Gaseosas"),  # 90% off, not technology
        product("c", "40"),  # 60% off: only the 50-79 topic
        product("d", "100"),  # no discount: no topic
    )

    assert got == {11: ["Producto a"], 12: ["Producto c"]}


async def test_a_topic_with_no_categories_takes_every_category(session: AsyncSession) -> None:
    await create(session, 11, 80, 99)

    got = await select(session, product("a", "10"), product("b", "10", category="Bebidas/Agua"))

    assert sorted(got[11]) == ["Producto a", "Producto b"]


async def test_the_edges_of_the_range_count(session: AsyncSession) -> None:
    await create(session, 11, 80, 99)

    got = await select(session, product("lo", "20"), product("hi", "1"), product("out", "21"))

    assert sorted(got[11]) == ["Producto hi", "Producto lo"]


async def test_a_paused_topic_gets_nothing(session: AsyncSession) -> None:
    await create(session, 11)
    await update_topic_handler(session).handle(
        UpdateTopicCommand(chat_id=CHAT, thread_id=11, enabled=False)
    )

    assert await select(session, product("a", "10")) == {}


async def test_an_offer_is_not_published_twice(session: AsyncSession) -> None:
    await create(session, 11)

    first = await select(session, product("a", "10"))
    second = await select(session, product("a", "10"))

    assert first == {11: ["Producto a"]}
    assert second == {}


async def test_a_cheaper_price_is_published_again_but_a_dearer_one_is_not(
    session: AsyncSession,
) -> None:
    await create(session, 11)
    await select(session, product("a", "10"))

    assert await select(session, product("a", "12")) == {}
    assert await select(session, product("a", "5")) == {11: ["Producto a"]}
    assert await select(session, product("a", "10")) == {}


async def test_a_created_topic_has_a_cap_of_20_offers_an_hour(session: AsyncSession) -> None:
    await create(session, 11)

    topic = (await session.exec(sql_select(Topic))).one()

    assert topic.max_per_hour == 20


async def test_a_topic_gets_at_most_its_cap_in_an_hour_the_biggest_first(
    session: AsyncSession,
) -> None:
    await create(session, 11)
    await set_cap(session, 11, 3)
    batch = [product(f"p{n:02d}", str(n + 1)) for n in range(5)]  # 99% down to 95% off

    first = await select(session, *batch)
    second = await select(session, *batch)
    later_batch = await select(session, product("late", "1"))

    assert first[11] == ["Producto p00", "Producto p01", "Producto p02"]
    assert second == {}
    assert later_batch == {}  # the cap is for the hour, not for the batch


async def test_the_cap_is_free_again_an_hour_later(session: AsyncSession) -> None:
    await create(session, 11)
    await set_cap(session, 11, 3)
    batch = [product(f"p{n:02d}", str(n + 1)) for n in range(5)]
    await select(session, *batch)

    await age_published_offers(session, hours=2)

    # The two the cap held back go out now; the three already published are not repeated.
    assert (await select(session, *batch))[11] == ["Producto p03", "Producto p04"]


async def test_only_what_is_left_of_the_cap_goes_out(session: AsyncSession) -> None:
    await create(session, 11)
    await set_cap(session, 11, 3)
    await select(session, product("a", "10"), product("b", "20"))

    got = await select(session, product("c", "1"), product("d", "2"), product("e", "3"))

    assert got[11] == ["Producto c"]


async def test_an_offer_with_no_time_does_not_count_against_the_cap(
    session: AsyncSession,
) -> None:
    await create(session, 11)
    await set_cap(session, 11, 3)
    await select(session, product("a", "10"), product("b", "11"), product("c", "12"))
    await session.exec(update(SentOffer).values(sent_at=None))  # as saved before the column
    await session.commit()

    got = await select(session, product("d", "1"), product("e", "2"), product("f", "3"))

    assert got[11] == ["Producto d", "Producto e", "Producto f"]


async def test_each_topic_has_its_own_cap(session: AsyncSession) -> None:
    await create(session, 11)
    await create(session, 12)
    await set_cap(session, 11, 2)
    await set_cap(session, 12, 3)

    got = await select(session, product("a", "1"), product("b", "2"), product("c", "3"))

    assert got == {
        11: ["Producto a", "Producto b"],
        12: ["Producto a", "Producto b", "Producto c"],
    }


async def test_a_cap_below_one_is_refused_by_the_database(session: AsyncSession) -> None:
    session.add(
        Topic(chat_id=CHAT, thread_id=99, name="t", min_percent=1, max_percent=99, max_per_hour=0)
    )

    with pytest.raises(IntegrityError):
        await session.commit()


async def test_a_deleted_topic_forgets_what_it_published(session: AsyncSession) -> None:
    await create(session, 11)
    await select(session, product("a", "10"))
    await delete_topic_handler(session).handle(DeleteTopicCommand(chat_id=CHAT, thread_id=11))
    await create(session, 11)

    assert await select(session, product("a", "10")) == {11: ["Producto a"]}


async def test_selecting_alone_records_nothing(session: AsyncSession) -> None:
    await create(session, 11)

    # The send was refused, so nothing was marked: the next round selects the same offer.
    first = await select_batches(session, product("a", "10"))
    second = await select_batches(session, product("a", "10"))

    assert [b.thread_id for b in first] == [b.thread_id for b in second] == [11]


async def test_a_marked_offer_is_not_selected_at_the_same_price(session: AsyncSession) -> None:
    await create(session, 11)

    await mark(session, await select_batches(session, product("a", "10")))

    assert await select_batches(session, product("a", "10")) == []


async def test_marking_a_topic_deleted_meanwhile_does_nothing(session: AsyncSession) -> None:
    await create(session, 11)
    batches = await select_batches(session, product("a", "10"))
    await delete_topic_handler(session).handle(DeleteTopicCommand(chat_id=CHAT, thread_id=11))

    await mark(session, batches)

    assert await select_batches(session, product("a", "10")) == []


async def test_the_offers_of_a_record_low_are_marked(session: AsyncSession) -> None:
    await create(session, 11)
    low, other = product("1", "10"), product("2", "10")

    [batch] = await select_topic_offers_handler(session).handle(
        SelectTopicOffersCommand(products=[low, other], record_lows=frozenset({("plazavea", "1")}))
    )

    assert {p.name: p.record_low for p in batch.products} == {
        "Producto 1": True,
        "Producto 2": False,
    }


async def test_a_published_offer_keeps_the_discount_it_had(session: AsyncSession) -> None:
    await create(session, 11)

    await select(session, product("a", "10"))  # 90% off

    assert (await session.exec(sql_select(SentOffer))).one().percent == 90


async def select_alone(session: AsyncSession, *products: ScrapedProduct) -> list[str]:
    """The names that go out at once, each in its own message: delivered, so recorded."""
    batches = await select_topic_offers_handler(session).handle(
        SelectTopicOffersCommand(products=products, alone=True)
    )
    await mark(session, batches)
    return [p.name for b in batches for p in b.products]


async def test_only_an_exceptional_offer_goes_out_alone(session: AsyncSession) -> None:
    await create(session, 11, 10, 99)

    got = await select_alone(
        session,
        product("error", "19", list_price="4999"),
        product("edge", "20"),  # 80% off and saves S/ 80
        product("cheap", "5", list_price="50"),  # 90% off, but it saves only S/ 45
        product("normal", "21"),  # 79% off
    )

    assert got == ["Producto error", "Producto edge"]


async def test_a_full_topic_still_gets_an_exceptional_offer_but_only_a_few_an_hour(
    session: AsyncSession,
) -> None:
    await create(session, 11, 10, 99)
    await set_cap(session, 11, 2)
    digest = await select_batches(session, product("a", "50"), product("b", "51"))
    for b in digest:
        prices = [p.model_copy(update={"heading": "t"}) for p in b.prices]
        await mark_offers_published_handler(session).handle(
            MarkOffersPublishedCommand(topic_id=b.topic_id, prices=prices)
        )

    got = await select_alone(session, *(product(f"p{n}", str(n + 1)) for n in range(7)))
    more = await select_alone(session, product("late", "1"))

    assert got == [f"Producto p{n}" for n in range(5)]
    assert more == []  # the next digest takes the rest


async def test_the_offers_of_a_topic_say_its_name(session: AsyncSession) -> None:
    created = await create(session, 11)

    [batch] = await select_batches(session, product("a", "10"))

    assert batch.topic_name == created.name


async def test_one_store_does_not_fill_a_digest_while_others_have_offers(
    session: AsyncSession,
) -> None:
    await create(session, 11, 10, 99)
    await set_cap(session, 11, 12)
    plazavea = [product(f"p{n:02d}", str(n + 1)) for n in range(15)]  # the 15 best discounts
    oechsle = [
        product(f"o{n}", str(50 + n)).model_copy(update={"store": "oechsle"}) for n in range(3)
    ]

    [batch] = await select_batches(session, *plazavea, *oechsle)

    # 8 of the first store, the 3 of the other one, and the place left over is for the next best.
    assert [p.name for p in batch.products] == [
        *(f"Producto p{n:02d}" for n in range(9)),
        *(f"Producto o{n}" for n in range(3)),
    ]
