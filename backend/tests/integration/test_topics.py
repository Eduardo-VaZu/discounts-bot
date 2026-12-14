"""The topics use cases against <DB_NAME>_test: what a topic is configured to show, and which
offers of a batch each topic gets, once."""

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from sqlmodel import delete
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Topic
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


async def test_a_topic_gets_a_few_offers_at_a_time_the_biggest_first(
    session: AsyncSession,
) -> None:
    await create(session, 11)
    batch = [product(f"p{n:02d}", str(n + 1)) for n in range(12)]  # 99% down to 88% off

    first = await select(session, *batch)
    second = await select(session, *batch)

    assert first[11] == [f"Producto p{n:02d}" for n in range(8)]
    assert second[11] == [f"Producto p{n:02d}" for n in range(8, 12)]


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
