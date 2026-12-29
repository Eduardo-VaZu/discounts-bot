"""The products use cases against <DB_NAME>_test: what a scraping round saves and /buscar reads."""

from collections.abc import AsyncIterator
from datetime import datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlmodel import col, delete, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Product
from src.persistency.repositories.product.product_repository_adapter import (
    ProductRepositoryAdapter,
)
from src.use_cases.products.dependencies import (
    list_categories_handler,
    search_discounted_products_handler,
    search_products_handler,
    sync_products_handler,
)
from src.use_cases.products.list_categories import ListCategoriesQuery
from src.use_cases.products.search_discounted_products import SearchDiscountedProductsQuery
from src.use_cases.products.search_products import SearchProductsQuery
from src.use_cases.products.sync_products import PriceChange, ScrapedProduct, SyncProductsCommand


def scraped(
    price: str,
    name: str = "Televisor 55",
    list_price: str | None = None,
    category: str = "Tecnologia/Televisores",
    image_url: str | None = None,
    cart_url: str | None = None,
) -> ScrapedProduct:
    return ScrapedProduct(
        store="tienda",
        sku=name,
        name=name,
        url="https://example.com/p",
        category=category,
        price=Decimal(price),
        list_price=Decimal(list_price or price),
        image_url=image_url,
        cart_url=cart_url,
    )


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Product))
        await s.commit()
        yield s


async def statements_of(session: AsyncSession, products: list[ScrapedProduct]) -> list[str]:
    seen: list[str] = []

    def record(_connection: object, _cursor: object, statement: str, *_rest: object) -> None:
        seen.append(statement)

    engine = get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", record)
    try:
        await sync_products_handler(session).handle(SyncProductsCommand(products))
    finally:
        event.remove(engine, "before_cursor_execute", record)
    return seen


async def statements_of_a_sync(session: AsyncSession, products: list[ScrapedProduct]) -> int:
    return len(await statements_of(session, products))


def writes(statements: list[str]) -> list[str]:
    return [s for s in statements if s.lstrip().upper().startswith(("INSERT", "UPDATE"))]


async def updated_at_of(session: AsyncSession, sku: str) -> datetime:
    """What the database holds, read as a column so the session's saved objects do not answer."""
    statement = select(col(Product.updated_at)).where(col(Product.sku) == sku)
    return (await session.exec(statement)).one()


def products_named(prefix: str, how_many: int, price: str) -> list[ScrapedProduct]:
    return [scraped(price, name=f"{prefix}{n}") for n in range(how_many)]


async def test_the_statements_of_a_sync_do_not_grow_with_the_new_products(
    session: AsyncSession,
) -> None:
    few = await statements_of_a_sync(session, products_named("a", 3, "100"))
    many = await statements_of_a_sync(session, products_named("b", 60, "100"))

    assert many == few


async def test_the_statements_of_a_sync_do_not_grow_with_the_changed_products(
    session: AsyncSession,
) -> None:
    await statements_of_a_sync(session, products_named("a", 3, "100"))
    await statements_of_a_sync(session, products_named("b", 60, "100"))

    few = await statements_of_a_sync(session, products_named("a", 3, "90"))
    many = await statements_of_a_sync(session, products_named("b", 60, "90"))

    assert many == few


async def test_a_new_product_is_saved_with_no_change(session: AsyncSession) -> None:
    synced = await sync_products_handler(session).handle(SyncProductsCommand([scraped("100")]))

    assert synced.changes == []
    assert len(await search_products_handler(session).handle(SearchProductsQuery("televisor"))) == 1


async def test_a_new_price_is_a_change(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    await handler.handle(SyncProductsCommand([scraped("100")]))

    synced = await handler.handle(SyncProductsCommand([scraped("90")]))

    assert [(c.old_price, c.product.price) for c in synced.changes] == [(Decimal(100), Decimal(90))]


async def test_a_new_cart_link_replaces_the_saved_one(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    await handler.handle(SyncProductsCommand([scraped("100")]))

    await handler.handle(SyncProductsCommand([scraped("100", cart_url="https://example.com/c")]))

    found = await search_products_handler(session).handle(SearchProductsQuery("televisor"))
    assert [p.cart_url for p in found] == ["https://example.com/c"]


async def test_the_same_price_is_no_change(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    await handler.handle(SyncProductsCommand([scraped("100")]))

    synced = await handler.handle(SyncProductsCommand([scraped("100.00")]))

    assert synced.changes == []


async def test_only_a_product_never_seen_before_is_created(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    old, new = scraped("100", name="Viejo"), scraped("100", name="Nuevo")
    first = await handler.handle(SyncProductsCommand([old]))

    second = await handler.handle(SyncProductsCommand([old, new]))

    assert first.created == {(old.store, old.sku)}
    assert second.created == {(new.store, new.sku)}


async def test_search_matches_part_of_the_name_ignoring_case(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand([scraped("100"), scraped("50", name="Lavadora")])
    )

    found = await search_products_handler(session).handle(SearchProductsQuery("LAVA"))

    assert [p.name for p in found] == ["Lavadora"]


async def offers(session: AsyncSession, category: str, limit: int = 10) -> list[str]:
    found = await search_discounted_products_handler(session).handle(
        SearchDiscountedProductsQuery(category, limit)
    )
    return [p.name for p in found]


async def test_offers_list_only_discounted_products_of_the_category(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [
                scraped("90", name="En oferta", list_price="100"),
                scraped("100", name="Sin descuento"),
                scraped("5", name="Otra categoria", list_price="10", category="Bebidas/Gaseosas"),
            ]
        )
    )

    assert await offers(session, "televisores") == ["En oferta"]


async def test_offers_match_any_level_of_the_category_path(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [scraped("5", "Inca Kola", list_price="10", category="Bebidas/Gaseosas/Personales")]
        )
    )

    assert await offers(session, "BEBIDAS") == ["Inca Kola"]
    assert await offers(session, "gaseosas") == ["Inca Kola"]


async def test_offers_come_biggest_percentage_off_first(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [
                scraped("90", name="Diez por ciento", list_price="100"),
                scraped("50", name="Cincuenta por ciento", list_price="100"),
                scraped("9", name="Veinte por ciento", list_price="11.25"),
            ]
        )
    )

    assert await offers(session, "televisores") == [
        "Cincuenta por ciento",
        "Veinte por ciento",
        "Diez por ciento",
    ]


async def test_offers_stop_at_the_limit(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand([scraped("5", name=f"P{n}", list_price="10") for n in range(3)])
    )

    assert len(await offers(session, "televisores", limit=2)) == 2


async def test_a_product_that_loses_its_discount_leaves_the_offers(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    await handler.handle(SyncProductsCommand([scraped("90", list_price="100")]))

    await handler.handle(SyncProductsCommand([scraped("100", list_price="100")]))

    assert await offers(session, "televisores") == []


async def test_offers_carry_the_image_and_follow_it_when_it_changes(session: AsyncSession) -> None:
    handler = sync_products_handler(session)
    await handler.handle(SyncProductsCommand([scraped("90", list_price="100", image_url="a.jpg")]))
    await handler.handle(SyncProductsCommand([scraped("90", list_price="100", image_url="b.jpg")]))

    found = await search_discounted_products_handler(session).handle(
        SearchDiscountedProductsQuery("televisores")
    )

    assert [p.image_url for p in found] == ["b.jpg"]


async def test_categories_count_the_offers_of_each_department(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [
                scraped("90", "A", list_price="100", category="Bebidas/Gaseosas"),
                scraped("5", "B", list_price="10", category="Bebidas/Aguas"),
                scraped("100", "C", category="Bebidas/Jugos"),
                scraped("5", "D", list_price="10", category="Packs/Gaseosas"),
                scraped("100", "E", category="Limpieza/Detergentes"),
            ]
        )
    )

    found = await list_categories_handler(session).handle(ListCategoriesQuery())

    assert [(c.name, c.offers) for c in found] == [("Bebidas", 2), ("Packs", 1)]


async def test_an_empty_category_reads_the_offers_of_every_category(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [
                scraped("90", name="A", list_price="100", category="Bebidas/Aguas"),
                scraped("50", name="B", list_price="100", category="Lacteos/Leches"),
                scraped("100", name="C"),
            ]
        )
    )

    found = await search_discounted_products_handler(session).handle(
        SearchDiscountedProductsQuery(category="", limit=100)
    )

    assert [p.name for p in found] == ["B", "A"]


async def test_a_price_below_every_price_seen_is_a_record_low(session: AsyncSession) -> None:
    async def sync(price: str) -> list[PriceChange]:
        synced = await sync_products_handler(session).handle(SyncProductsCommand([scraped(price)]))
        return synced.changes

    assert await sync("100") == []  # first sight: no history, so no record
    [dropped] = await sync("80")
    [recovered] = await sync("100")
    [cheaper_than_now_only] = await sync("90")
    [new_low] = await sync("70")

    assert dropped.record_low
    assert not recovered.record_low
    assert not cheaper_than_now_only.record_low  # 80 was cheaper once
    assert new_low.record_low
    assert new_low.product.record_low


async def age_by(session: AsyncSession, name: str, how_long: timedelta) -> None:
    """Makes a saved product look like it was last read `how_long` ago."""
    await session.exec(
        update(Product)
        .where(col(Product.name) == name)
        .values(updated_at=col(Product.updated_at) - how_long)
    )


async def age(session: AsyncSession, name: str, days: int) -> None:
    await age_by(session, name, timedelta(days=days))


async def sync_one(session: AsyncSession, product: ScrapedProduct) -> None:
    await sync_products_handler(session).handle(SyncProductsCommand([product]))


async def test_a_product_not_read_for_a_week_is_not_found_by_name(session: AsyncSession) -> None:
    await sync_one(session, scraped("100", name="Televisor viejo"))
    await sync_one(session, scraped("100", name="Televisor nuevo"))
    await age(session, "Televisor viejo", 8)

    found = await search_products_handler(session).handle(SearchProductsQuery("televisor"))

    assert [p.name for p in found] == ["Televisor nuevo"]


async def test_a_product_not_read_for_a_week_is_not_an_offer(session: AsyncSession) -> None:
    await sync_one(session, scraped("50", name="Viejo", list_price="100"))
    await sync_one(session, scraped("50", name="Nuevo", list_price="100"))
    await age(session, "Viejo", 8)

    found = await search_discounted_products_handler(session).handle(
        SearchDiscountedProductsQuery("televisores")
    )

    assert [p.name for p in found] == ["Nuevo"]


async def test_a_product_not_read_for_a_week_is_not_counted_in_its_department(
    session: AsyncSession,
) -> None:
    await sync_one(session, scraped("50", name="Viejo", list_price="100", category="Hogar/Sala"))
    await sync_one(session, scraped("50", name="Nuevo", list_price="100", category="Hogar/Sala"))
    await age(session, "Viejo", 8)

    found = await list_categories_handler(session).handle(ListCategoriesQuery())

    assert [(c.name, c.offers) for c in found] == [("Hogar", 1)]


async def test_a_product_not_read_for_a_week_is_not_in_a_topic_backfill(
    session: AsyncSession,
) -> None:
    await sync_one(session, scraped("50", name="Viejo", list_price="100"))
    await sync_one(session, scraped("50", name="Nuevo", list_price="100"))
    await age(session, "Viejo", 8)

    found = await ProductRepositoryAdapter(session).find_discounted_between(1, 99, [], 10)

    assert [p.name for p in found] == ["Nuevo"]


async def test_the_sync_still_finds_a_product_not_read_for_a_week_and_it_comes_back(
    session: AsyncSession,
) -> None:
    await sync_one(session, scraped("100", name="Televisor"))
    await age(session, "Televisor", 8)
    repository = ProductRepositoryAdapter(session)

    assert len(await repository.find_by_store_and_skus("tienda", ["Televisor"])) == 1
    assert await search_products_handler(session).handle(SearchProductsQuery("televisor")) == []

    await sync_one(session, scraped("100", name="Televisor"))  # a round reads it again

    found = await search_products_handler(session).handle(SearchProductsQuery("televisor"))
    assert [p.name for p in found] == ["Televisor"]


async def test_search_treats_percent_and_underscore_literally(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [
                scraped("10", name="Cable 100% cobre"),
                scraped("10", name="Cable 1000 cobre"),
                scraped("10", name="Pack_A"),
                scraped("10", name="PackXA"),
            ]
        )
    )

    percent = await search_products_handler(session).handle(SearchProductsQuery("100%"))
    underscore = await search_products_handler(session).handle(SearchProductsQuery("Pack_A"))

    assert [p.name for p in percent] == ["Cable 100% cobre"]
    assert [p.name for p in underscore] == ["Pack_A"]


async def test_an_offers_search_treats_percent_literally(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [
                scraped("5", name="a", list_price="10", category="Ofertas 100%/Varios"),
                scraped("5", name="b", list_price="10", category="Ofertas 1000/Varios"),
            ]
        )
    )

    assert await offers(session, "100%") == ["a"]


async def test_a_department_button_lists_its_own_department_and_no_other_with_its_name(
    session: AsyncSession,
) -> None:
    await sync_products_handler(session).handle(
        SyncProductsCommand(
            [
                scraped("5", name="own", list_price="10", category="Hogar/Cocina"),
                scraped(
                    "5", name="inside", list_price="10", category="Tecnologia/Hogar inteligente"
                ),
                scraped("5", name="other", list_price="10", category="Hogar y Muebles/Sala"),
            ]
        )
    )

    found = await search_discounted_products_handler(session).handle(
        SearchDiscountedProductsQuery("hogar", 10, department=True)
    )
    counts = {
        c.name: c.offers
        for c in await list_categories_handler(session).handle(ListCategoriesQuery())
    }

    assert [p.name for p in found] == ["own"]
    assert counts["Hogar"] == len(found)  # the number on the button is the list it opens


# A product read again with nothing changed is not written again, yet its updated_at is the mark
# that keeps it in search for a week, so it is touched once a day.
def named(count: int) -> list[ScrapedProduct]:
    return products_named("p", count, "100")


async def test_a_second_identical_sync_writes_nothing(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(SyncProductsCommand(named(60)))

    assert writes(await statements_of(session, named(60))) == []


async def test_a_second_identical_sync_keeps_updated_at(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(SyncProductsCommand(named(3)))
    before = await updated_at_of(session, "p1")

    await sync_products_handler(session).handle(SyncProductsCommand(named(3)))

    assert await updated_at_of(session, "p1") == before


async def test_only_the_changed_products_of_a_batch_move_updated_at(session: AsyncSession) -> None:
    await sync_products_handler(session).handle(SyncProductsCommand(named(60)))
    before = {sku: await updated_at_of(session, sku) for sku in ("p0", "p1")}
    batch = named(60)
    batch[0] = scraped("90", name="p0")

    synced = await sync_products_handler(session).handle(SyncProductsCommand(batch))

    assert [c.sku for c in synced.changes] == ["p0"]
    assert await updated_at_of(session, "p0") > before["p0"]
    assert await updated_at_of(session, "p1") == before["p1"]


async def test_an_unchanged_product_not_read_for_a_day_is_touched(session: AsyncSession) -> None:
    await sync_one(session, scraped("100", name="Televisor"))
    await age_by(session, "Televisor", timedelta(hours=25))
    before = await updated_at_of(session, "Televisor")

    await sync_one(session, scraped("100", name="Televisor"))

    assert await updated_at_of(session, "Televisor") > before


async def test_an_unchanged_product_read_within_a_day_is_not_touched(session: AsyncSession) -> None:
    await sync_one(session, scraped("100", name="Televisor"))
    await age_by(session, "Televisor", timedelta(hours=23))
    before = await updated_at_of(session, "Televisor")

    await sync_one(session, scraped("100", name="Televisor"))

    assert await updated_at_of(session, "Televisor") == before


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", "Televisor 55 pulgadas"),
        ("url", "https://example.com/other"),
        ("category", "Tecnologia/Pantallas"),
        ("list_price", Decimal(150)),
        ("image_url", "https://example.com/i.jpg"),
        ("cart_url", "https://example.com/c"),
    ],
)
async def test_a_change_in_any_field_is_saved_and_touches_updated_at(
    session: AsyncSession, field: str, value: object
) -> None:
    first = scraped("100")
    await sync_one(session, first)
    before = await updated_at_of(session, first.sku)

    await sync_one(session, first.model_copy(update={field: value}))

    saved = (await session.exec(select(Product).where(col(Product.sku) == first.sku))).one()
    assert getattr(saved, field) == value
    assert await updated_at_of(session, first.sku) > before


async def test_a_row_saved_before_the_lowest_price_column_is_filled_by_the_next_sync(
    session: AsyncSession,
) -> None:
    await sync_one(session, scraped("100", name="Televisor"))
    await session.exec(update(Product).values(lowest_price=None))
    before = await updated_at_of(session, "Televisor")

    await sync_one(session, scraped("100", name="Televisor"))

    saved = (await session.exec(select(Product).where(col(Product.sku) == "Televisor"))).one()
    assert saved.lowest_price == Decimal(100)
    assert await updated_at_of(session, "Televisor") > before
