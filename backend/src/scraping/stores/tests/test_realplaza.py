from decimal import Decimal
from pathlib import Path

import pytest
from httpx import AsyncClient, HTTPStatusError, MockTransport, ReadTimeout, Request, Response

from src.scraping.stores import STORES
from src.scraping.stores.realplaza import RealPlazaScraper
from src.use_cases.products.sync_products import ScrapedProduct

# Four real promotions of Real Plaza Primavera, trimmed to the fields the reader uses and with
# their dates widened so the test does not expire; plus two made by hand: one ended in 2020
# (id 1) and one whose badge has no price, "2x1" (id 2).
PAGE = (Path(__file__).parent / "realplaza_page.html").read_text()


async def no_pause(_: float) -> None:
    return None


def reader(seen: list[Request], status: int = 200) -> AsyncClient:
    def answer(request: Request) -> Response:
        seen.append(request)
        return Response(status, text=PAGE)

    return AsyncClient(transport=MockTransport(answer))


def scraper(*malls: str) -> RealPlazaScraper:
    return RealPlazaScraper("https://www.realplaza.com", malls, sleep=no_pause)


async def read_products(http: AsyncClient, *malls: str) -> list[ScrapedProduct]:
    return [p for batch in [b async for b in scraper(*malls).scrape(http)] for p in batch]


def test_real_plaza_is_the_last_store_scraped() -> None:
    assert [store.name for store in STORES][-1] == "realplaza"


async def test_a_promotion_is_a_product_with_its_regular_price() -> None:
    async with reader([]) as http:
        products = await read_products(http, "primavera")

    by_sku = {p.sku: p for p in products}
    pizza = by_sku["10518"]
    assert (pizza.store, pizza.price, pizza.list_price) == (
        "realplaza",
        Decimal("12.90"),
        Decimal("20.90"),
    )
    assert pizza.name == "Pizza Hut - 1 pizza mediana (americana, pepperoni)"
    assert pizza.category == "Comida"
    assert pizza.url == "https://www.realplaza.com/primavera/promociones/pizza-hut-s-1290"
    assert pizza.image_url is not None and pizza.cart_url is None
    # "Precio regular S/ 28.70" with no colon and "A S/17.90" as the badge both read.
    assert (by_sku["10241"].price, by_sku["10241"].list_price) == (
        Decimal("17.90"),
        Decimal("28.70"),
    )
    assert by_sku["10476"].list_price == Decimal("41.40")


async def test_a_promotion_with_no_regular_price_is_saved_without_a_discount() -> None:
    async with reader([]) as http:
        products = await read_products(http, "primavera")

    fridays = next(p for p in products if p.sku == "10530")
    assert fridays.price == fridays.list_price == Decimal("49.90")


async def test_an_ended_promotion_and_a_badge_without_a_price_are_left_out() -> None:
    async with reader([]) as http:
        skus = {p.sku for p in await read_products(http, "primavera")}

    assert skus == {"10518", "10476", "10530", "10241"}


async def test_each_mall_is_read_once_in_order_and_gives_one_batch() -> None:
    seen: list[Request] = []
    async with reader(seen) as http:
        batches = [b async for b in scraper("primavera", "pro").scrape(http)]

    assert [r.url.path for r in seen] == ["/primavera/promociones", "/pro/promociones"]
    # The same page for both malls: a promotion read twice is still one product.
    assert len(batches) == 1 and len(batches[0]) == 4


async def test_a_mall_that_fails_gives_the_store_up() -> None:
    async with reader([], status=503) as http:
        with pytest.raises(HTTPStatusError):
            [b async for b in scraper("primavera").scrape(http)]


async def test_a_mall_that_answers_on_the_second_try_costs_nothing() -> None:
    seen: list[Request] = []

    def answer(request: Request) -> Response:
        seen.append(request)
        if len(seen) == 1:
            raise ReadTimeout("slow", request=request)
        return Response(200, text=PAGE)

    async with AsyncClient(transport=MockTransport(answer)) as http:
        products = await read_products(http, "primavera")

    assert len(seen) == 2 and len(products) == 4


async def test_a_price_with_thousands_is_read_whole() -> None:
    page = PAGE.replace("20.90", "1,299.90").replace("S/ 12.90", "S/ 1,099")
    assert page != PAGE

    def answer(_: Request) -> Response:
        return Response(200, text=page)

    async with AsyncClient(transport=MockTransport(answer)) as http:
        products = await read_products(http, "primavera")

    pizza = next(p for p in products if p.sku == "10518")
    assert (pizza.price, pizza.list_price) == (Decimal("1099"), Decimal("1299.90"))


async def test_a_reread_finds_the_asked_promotions_and_calls_the_others_gone() -> None:
    async with reader([]) as http:
        rereads = [
            r async for r in scraper("primavera").scrape_products(http, ["10518", "1", "777"])
        ]

    assert len(rereads) == 1
    assert [p.sku for p in rereads[0].found] == ["10518"]
    assert sorted(rereads[0].gone) == ["1", "777"]
    assert rereads[0].store == "realplaza"


def test_a_mall_store_has_its_own_interval_only_when_it_was_given_one() -> None:
    assert RealPlazaScraper("https://www.realplaza.com", ()).interval_minutes is None
    assert (
        RealPlazaScraper("https://www.realplaza.com", (), interval_minutes=360).interval_minutes
        == 360
    )
