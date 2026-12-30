"""Filling a topic from the offers the database already holds, the moment it is made or changed."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlmodel import delete, update
from sqlmodel.ext.asyncio.session import AsyncSession

from src import worker
from src.config import get_engine
from src.notifications import Notifier
from src.persistency.models import Product, Topic
from src.persistency.repositories.product.product_repository_adapter import (
    ProductRepositoryAdapter,
)
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.backfill_topic import BackfillTopicCommand
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.dependencies import (
    backfill_topic_handler,
    create_topic_handler,
    mark_offers_published_handler,
    select_topic_offers_handler,
    update_topic_handler,
)
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.select_topic_offers import SelectTopicOffersCommand
from src.use_cases.topics.update_topic import UpdateTopicCommand

CHAT = -1001234567890
THREAD = 11


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))
        await s.exec(delete(Product))
        await s.commit()
        yield s


async def save_product(
    session: AsyncSession,
    sku: str,
    price: str,
    list_price: str = "100",
    category: str = "Tecnologia/Laptops",
) -> None:
    session.add(
        Product(
            store="plazavea",
            sku=sku,
            name=f"Producto {sku}",
            url=f"https://example.com/{sku}",
            category=category,
            price=Decimal(price),
            list_price=Decimal(list_price),
            updated_at=datetime.now(UTC),
        )
    )
    await session.commit()


async def create_topic(
    session: AsyncSession, low: int = 60, high: int = 99, words: tuple[str, ...] = ("tecnologia",)
) -> None:
    command = CreateTopicCommand(
        chat_id=CHAT,
        thread_id=THREAD,
        name="Tema",
        min_percent=low,
        max_percent=high,
        categories=words,
    )
    await create_topic_handler(session).handle(command)


async def backfill(session: AsyncSession, delivered: bool = True) -> list[str] | None:
    """The names the topic gets now, or None when there is nothing to publish. Delivered offers
    are recorded, as the worker does."""
    offers = await backfill_topic_handler(session).handle(
        BackfillTopicCommand(chat_id=CHAT, thread_id=THREAD)
    )
    if offers is None:
        return None
    if delivered:
        await mark_offers_published_handler(session).handle(
            MarkOffersPublishedCommand(topic_id=offers.topic_id, prices=offers.prices)
        )
    return [p.name for p in offers.products]


async def test_a_new_topic_gets_the_best_offers_already_saved(session: AsyncSession) -> None:
    await save_product(session, "b", "30")  # 70% off
    await save_product(session, "a", "10")  # 90% off
    await save_product(session, "wrong-category", "10", category="Bebidas/Gaseosas")
    await save_product(session, "too-small", "50")  # 50% off: under the range
    await save_product(session, "no-discount", "100")
    await create_topic(session)

    assert await backfill(session) == ["Producto a", "Producto b"]


async def test_the_offers_are_not_sent_a_second_time(session: AsyncSession) -> None:
    await save_product(session, "a", "10")
    await create_topic(session)

    assert await backfill(session) == ["Producto a"]
    assert await backfill(session) is None


async def test_a_refused_backfill_is_retried(session: AsyncSession) -> None:
    await save_product(session, "a", "10")
    await create_topic(session)

    assert await backfill(session, delivered=False) == ["Producto a"]
    assert await backfill(session) == ["Producto a"]


async def test_a_topic_gets_at_most_its_cap_of_offers_in_an_hour(session: AsyncSession) -> None:
    for n in range(12):  # 99% down to 88% off
        await save_product(session, f"p{n:02d}", str(n + 1))
    await create_topic(session)
    await session.exec(update(Topic).values(max_per_hour=8))
    await session.commit()

    assert await backfill(session) == [f"Producto p{n:02d}" for n in range(8)]
    assert await backfill(session) is None  # the cap is full until the hour passes


async def test_what_a_scraping_round_published_is_not_repeated(session: AsyncSession) -> None:
    await save_product(session, "a", "10")
    await create_topic(session)
    scraped = ScrapedProduct(
        store="plazavea",
        sku="a",
        name="Producto a",
        url="https://example.com/a",
        category="Tecnologia/Laptops",
        price=Decimal("10"),
        list_price=Decimal("100"),
    )
    batches = await select_topic_offers_handler(session).handle(
        SelectTopicOffersCommand(products=[scraped])
    )
    for b in batches:
        await mark_offers_published_handler(session).handle(
            MarkOffersPublishedCommand(topic_id=b.topic_id, prices=b.prices)
        )

    assert await backfill(session) is None


async def test_a_discount_that_rounds_into_the_range_counts(session: AsyncSession) -> None:
    await save_product(session, "edge", "41", list_price="200")  # 79.5% off, shown as -80%
    await create_topic(session, 80, 99)

    assert await backfill(session) == ["Producto edge"]


async def test_a_discount_that_rounds_down_into_the_range_counts(session: AsyncSession) -> None:
    # 80.5% off is shown as -80% (half to even): the SQL shortlist must not drop it at the top.
    await save_product(session, "edge", "39", list_price="200")
    await create_topic(session, 60, 80)

    assert await backfill(session) == ["Producto edge"]


async def test_a_word_with_a_wildcard_character_matches_literally(session: AsyncSession) -> None:
    await save_product(session, "plain", "10", category="Oferta 50 Tecnologia")
    await save_product(session, "literal", "10", category="Oferta 50% Tecnologia")

    found = await ProductRepositoryAdapter(session).find_discounted_between(1, 99, ["50%"], 10)

    assert [p.sku for p in found] == ["literal"]


async def test_the_shortlist_reads_the_words_as_the_matcher_does(session: AsyncSession) -> None:
    await save_product(session, "accents", "10", category="Lácteos")
    await save_product(session, "department", "10", category="Dormitorio")
    await save_product(session, "deeper", "10", category="Muebles/Dormitorio/Camas")
    await create_topic(session, words=("lacteos", "dormitorio/"))

    assert sorted(await backfill(session) or []) == ["Producto accents", "Producto department"]


async def test_the_shortlist_keeps_to_the_price_range_of_the_topic(session: AsyncSession) -> None:
    # The biggest discounts come first: with no price filter they would fill the shortlist.
    for sku, price in (("one", "1"), ("two", "2"), ("five", "5"), ("six", "6")):
        await save_product(session, sku, price)

    found = await ProductRepositoryAdapter(session).find_discounted_between(
        1, 99, [], 10, above_price=Decimal(1), max_price=Decimal(5)
    )

    assert [p.sku for p in found] == ["two", "five"]


async def test_a_topic_with_no_words_skips_a_product_with_no_category(
    session: AsyncSession,
) -> None:
    await save_product(session, "lost", "10", category="")
    await create_topic(session, words=())

    assert await backfill(session) is None


async def test_a_paused_or_unknown_topic_gets_nothing(session: AsyncSession) -> None:
    await save_product(session, "a", "10")
    assert await backfill(session) is None  # no topic yet

    await create_topic(session)
    await update_topic_handler(session).handle(
        UpdateTopicCommand(chat_id=CHAT, thread_id=THREAD, enabled=False)
    )

    assert await backfill(session) is None


class YieldingNotifier(Notifier):
    """Lets the other task run on every send, as the 3.5 s of pacing do in the real notifier."""

    def __init__(self) -> None:
        self.sent: list[str] = []

    async def subscribers(self) -> list[int]:
        return []

    async def notify_topic(self, chat_id: int, thread_id: int | None, text: str) -> int | None:
        await asyncio.sleep(0)
        self.sent.append(text)
        return 800 + len(self.sent)

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        return True


async def test_a_round_and_a_topic_fill_at_once_do_not_repeat_offers_or_pass_the_cap(
    session: AsyncSession,
) -> None:
    for n in range(5):
        await save_product(session, f"p{n}", str(n + 1))
    await create_topic(session)
    await session.exec(update(Topic).values(max_per_hour=3))
    await session.commit()
    scraped = [
        ScrapedProduct(
            store="plazavea",
            sku=f"p{n}",
            name=f"Producto p{n}",
            url=f"https://example.com/p{n}",
            category="Tecnologia/Laptops",
            price=Decimal(n + 1),
            list_price=Decimal("100"),
        )
        for n in range(5)
    ]
    notifier = YieldingNotifier()

    async def saved_and_published() -> None:
        changes = await worker.save_batch(scraped)
        await worker.publish_batch(notifier, (), scraped, changes, worker.DropBudget(8))

    # /tema creates a topic while a round is publishing its batch: both look at the same hour.
    await asyncio.gather(saved_and_published(), worker.fill_topic(notifier, (), CHAT, THREAD))

    assert len(notifier.sent) == 3
    assert len(set(notifier.sent)) == 3
