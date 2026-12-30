"""The stores of one group list the same product under the same name: a topic shows it once."""

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from sqlmodel import delete, update
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Product, SentOffer, Topic
from src.use_cases.products.dependencies import sync_products_handler
from src.use_cases.products.sync_products import ScrapedProduct, SyncProductsCommand
from src.use_cases.topics.backfill_topic import BackfillTopicCommand
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.dependencies import (
    backfill_topic_handler,
    create_topic_handler,
    mark_offers_published_handler,
    select_topic_offers_handler,
)
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.select_topic_offers import SelectTopicOffersCommand

CHAT = -1001234567890
THREAD = 11


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Topic))  # the sent offers go with them: ON DELETE CASCADE
        await s.exec(delete(Product))
        await s.commit()
        await create_topic_handler(s).handle(
            CreateTopicCommand(
                chat_id=CHAT, thread_id=THREAD, name="t", min_percent=1, max_percent=99
            )
        )
        yield s


def offer(store: str, price: str, name: str = "Foco LED", sku: str = "1") -> ScrapedProduct:
    return ScrapedProduct(
        store=store,
        sku=sku,
        name=name,
        url=f"https://example.com/{store}/{sku}",
        category="Iluminacion/Focos",
        price=Decimal(price),
        list_price=Decimal(100),
    )


async def publish(session: AsyncSession, *products: ScrapedProduct) -> list[tuple[str, str]]:
    """What the topic publishes of a batch, by (store, sku): saved, chosen and delivered."""
    await sync_products_handler(session).handle(SyncProductsCommand(products))
    batches = await select_topic_offers_handler(session).handle(SelectTopicOffersCommand(products))
    for b in batches:
        await mark_offers_published_handler(session).handle(
            MarkOffersPublishedCommand(topic_id=b.topic_id, prices=b.prices)
        )
    return [(p.store, p.sku) for b in batches for p in b.prices]


async def test_a_product_the_topic_shows_is_not_repeated_from_another_store(
    session: AsyncSession,
) -> None:
    assert await publish(session, offer("plazavea", "10", "Foco Cálido")) == [("plazavea", "1")]

    # Each store writes the accents and the capitals its own way.
    assert await publish(session, offer("oechsle", "10", "FOCO CALIDO")) == []
    assert await publish(session, offer("promart", "12", "Foco cálido")) == []
    assert await publish(session, offer("oechsle", "10", "Foco Frío")) == [("oechsle", "1")]


async def test_another_store_that_sells_it_cheaper_is_published(session: AsyncSession) -> None:
    await publish(session, offer("plazavea", "10"))

    assert await publish(session, offer("oechsle", "9")) == [("oechsle", "1")]


async def test_one_batch_with_the_product_of_two_stores_shows_it_once(
    session: AsyncSession,
) -> None:
    got = await publish(session, offer("plazavea", "10"), offer("oechsle", "8"))

    assert got == [("oechsle", "1")]


async def test_a_new_topic_is_not_filled_with_the_same_product_twice(
    session: AsyncSession,
) -> None:
    both = [offer("plazavea", "10"), offer("oechsle", "10")]
    await sync_products_handler(session).handle(SyncProductsCommand(both))

    offers = await backfill_topic_handler(session).handle(
        BackfillTopicCommand(chat_id=CHAT, thread_id=THREAD)
    )

    assert offers is not None
    assert len(offers.products) == 1


async def test_a_store_that_lists_a_product_under_two_skus_shows_it_once(
    session: AsyncSession,
) -> None:
    one, other = (offer("oechsle", "35.90", "Repetidor Wifi", sku) for sku in ("1", "2"))

    assert await publish(session, one) == [("oechsle", "1")]
    assert await publish(session, other) == []


async def test_a_store_shows_both_products_of_one_name_when_their_prices_differ(
    session: AsyncSession,
) -> None:
    # The sizes of a mattress may share the name: the price tells them apart.
    small, big = offer("oechsle", "20", "Colchon", "1"), offer("oechsle", "30", "Colchon", "2")

    assert await publish(session, small, big) == [("oechsle", "1"), ("oechsle", "2")]


async def test_the_variants_of_a_tottus_article_are_shown_once_per_price(
    session: AsyncSession,
) -> None:
    # Its variants open one page; another article may have the same name.
    page = {"url": "https://example.com/tottus/articulo/7/zapatilla"}
    red, blue, green = (
        offer("tottus", price, "Zapatilla", sku).model_copy(update=page)
        for sku, price in (("7/1", "10"), ("7/2", "10"), ("7/3", "12"))
    )

    assert await publish(session, red) == [("tottus", "7/1")]
    assert await publish(session, blue, green) == [("tottus", "7/3")]
    assert await publish(session, offer("tottus", "10", "Zapatilla", "8/1")) == [("tottus", "8/1")]


async def test_when_the_shown_offer_ends_the_other_store_takes_its_place(
    session: AsyncSession,
) -> None:
    await publish(session, offer("plazavea", "10"))
    await session.exec(update(SentOffer).values(ended=True))
    await session.commit()

    assert await publish(session, offer("oechsle", "10")) == [("oechsle", "1")]


async def test_a_promotion_of_real_plaza_is_shown_once_and_not_once_per_mall(
    session: AsyncSession,
) -> None:
    combo = "Bembos - Clásica + papa regular"
    arequipa, cusco, piura = (offer("realplaza", "17.90", combo, sku) for sku in ("1", "2", "3"))

    assert await publish(session, arequipa, cusco) == [("realplaza", "1")]
    assert await publish(session, piura) == []  # each mall comes in its own batch
    assert await publish(session, offer("realplaza", "12.90", combo, "3")) == [("realplaza", "3")]
