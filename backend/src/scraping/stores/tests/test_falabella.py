import json
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient, MockTransport, Request, Response

from src.scraping.polite_get import StoreUnavailable
from src.scraping.store_scraper import Reread
from src.scraping.stores import STORES
from src.scraping.stores.falabella import FalabellaScraper
from src.use_cases.products.sync_products import ScrapedProduct

BASE_URL = "https://www.tottus.com.pe"
SITE = f"{BASE_URL}/tottus-pe"


async def no_sleep(_seconds: float) -> None:
    """The pauses between requests and between retries are not waited for in a test."""


def scraper(walk_last: frozenset[str] = frozenset(), max_rereads: int = 300) -> FalabellaScraper:
    return FalabellaScraper(
        "tottus",
        BASE_URL,
        "tottus-pe",
        walk_last=walk_last,
        max_rereads=max_rereads,
        pause_seconds=0,
        sleep=no_sleep,
    )


def prices(**by_type: str) -> list[dict[str, Any]]:
    return [{"type": name, "price": [value], "crossed": False} for name, value in by_type.items()]


def item(product_id: str, **by_type: str) -> dict[str, Any]:
    return {
        "productId": product_id,
        "skuId": f"{product_id}1",
        "displayName": f"Arroz {product_id}",
        "url": f"{SITE}/articulo/{product_id}/arroz-{product_id}",
        "mediaUrls": [f"https://media.tottus.com.pe/tottusPE/{product_id}/public"],
        "prices": prices(**(by_type or {"internetPrice": "9.50", "normalPrice": "10"})),
    }


def html(page_props: dict[str, Any]) -> str:
    data = json.dumps({"props": {"pageProps": page_props}})
    return f'<html><script id="__NEXT_DATA__" type="application/json">{data}</script></html>'


def home(*ids: str) -> str:
    links: list[Any] = [f"{SITE}/lista/{i}/x" for i in ids]
    links[0] = {"href": links[0]}  # the menu gives some links as text and some inside `href`
    menu = [{"item_url": link} for link in links]
    navigation = {"sisNavigationMenu": {"entry": {"categories": menu}}}
    return html({"serverData": {"headerData": navigation}})


def listing(label: str, items: list[Any], count: int | None = None) -> str:
    return html(
        {
            "results": items,
            "pagination": {"count": len(items) if count is None else count, "perPage": 48},
            "breadCrumbData": [{"label": label}],
        }
    )


def store(
    departments: dict[str, list[list[Any]]],
    broken: frozenset[str] = frozenset(),
    seen: list[str] | None = None,
) -> MockTransport:
    """The site: `departments` maps a category id to its pages; a `broken` one redirects to a
    page that is not a listing."""

    def answer(request: Request) -> Response:
        if seen is not None:
            seen.append(f"{request.url.path}?{request.url.query.decode()}")
        if request.url.path == "/tottus-pe":
            return Response(200, text=home(*departments))
        category = request.url.path.split("/")[3]
        if category in broken:
            return Response(200, text=html({}))
        pages = departments[category]
        page = int(request.url.params["page"])
        count = (len(pages) - 1) * 48 + len(pages[-1])
        return Response(200, text=listing(f"Dept {category}", pages[page - 1], count))

    return MockTransport(answer)


async def scrape(transport: MockTransport, **options: Any) -> list[list[ScrapedProduct]]:
    async with AsyncClient(transport=transport) as http:
        return [batch async for batch in scraper(**options).scrape(http)]


async def test_one_batch_per_department_with_no_sku_twice() -> None:
    batches = await scrape(
        store({"CATG1": [[item("1")]], "CATG2": [[item("1"), item("2")]]}),
    )

    assert [[p.sku for p in batch] for batch in batches] == [["1/11"], ["2/21"]]
    first = batches[0][0]
    assert (first.store, first.name, first.category, first.cart_url) == (
        "tottus",
        "Arroz 1",
        "Dept CATG1",
        None,
    )
    assert first.url == f"{SITE}/articulo/1/arroz-1"
    assert first.image_url == "https://media.tottus.com.pe/tottusPE/1/public"


async def test_every_page_of_a_department_is_read_and_none_past_its_last() -> None:
    pages = [[item(str(n)) for n in range(48)], [item("99")]]
    seen: list[str] = []

    batches = await scrape(store({"CATG1": pages}, seen=seen))

    assert len(batches[0]) == 49
    # By price: in the default order the pages repeat products and never show others.
    query = "sortBy=derived.currentPrice%2Casc"
    assert seen[1:] == [f"/tottus-pe/lista/CATG1/x?page={n}&{query}" for n in (1, 2)]


async def test_the_departments_to_walk_last_are_read_after_the_rest() -> None:
    batches = await scrape(
        store({"CATG9": [[item("1")]], "CATG2": [[item("1")]]}),
        walk_last=frozenset({"CATG9"}),
    )

    assert [p.category for batch in batches for p in batch] == ["Dept CATG2"]


@pytest.mark.parametrize(
    ("given", "price", "list_price"),
    [
        ({"eventPrice": "8", "internetPrice": "9", "normalPrice": "10"}, "8", "10"),
        ({"internetPrice": "9", "normalPrice": "10", "cmrPrice": "5"}, "9", "10"),
        ({"normalPrice": "10", "cmrPrice": "5"}, "10", "10"),
        ({"internetPrice": "1,299.90"}, "1299.90", "1299.90"),
        ({"internetPrice": "12", "normalPrice": "10"}, "12", "12"),
    ],
)
async def test_the_price_is_what_a_buyer_without_the_store_card_pays(
    given: dict[str, str], price: str, list_price: str
) -> None:
    [[found]] = await scrape(store({"CATG1": [[item("1", **given)]]}))

    assert (found.price, found.list_price) == (Decimal(price), Decimal(list_price))


async def test_an_item_that_cannot_be_read_or_has_only_a_card_price_is_skipped() -> None:
    items = [{"productId": "7"}, item("8", cmrPrice="5"), item("1")]

    [batch] = await scrape(store({"CATG1": [items]}))

    assert [p.sku for p in batch] == ["1/11"]


async def test_a_department_that_is_not_a_listing_does_not_stop_the_others() -> None:
    batches = await scrape(
        store({"CATG1": [[item("1")]], "CATG2": [[item("2")]]}, broken=frozenset({"CATG1"}))
    )

    assert [p.sku for batch in batches for p in batch] == ["2/21"]


async def test_three_departments_failing_in_a_row_give_the_store_up() -> None:
    ids = ["CATG1", "CATG2", "CATG3"]

    with pytest.raises(StoreUnavailable):
        await scrape(store({i: [[item(i)]] for i in ids}, broken=frozenset(ids)))


def product_page(product_id: str, *, sku: str = "", out: bool = False, buyable: bool = True) -> str:
    variant = {
        "id": sku or f"{product_id}1",
        "isPurchaseable": buyable,
        "prices": prices(internetPrice="9.50", normalPrice="10"),
        "medias": [{"url": f"https://media.falabella.com/tottusPE/{product_id}/public"}],
    }
    return html(
        {
            "productData": {
                "id": product_id,
                "name": f"Arroz {product_id}",
                "slug": f"arroz-{product_id}",
                "currentVariant": variant["id"],
                "isOutOfStock": out,
                "variants": [variant],
                "breadCrumb": [{"label": "Arroz"}, {"label": "Dept CATG1"}],
            }
        }
    )


async def reread(
    pages: dict[str, Response], skus: list[str], using: FalabellaScraper | None = None
) -> list[Reread]:
    def answer(request: Request) -> Response:
        return pages[request.url.path.split("/")[3]]

    async with AsyncClient(transport=MockTransport(answer)) as http:
        return [r async for r in (using or scraper()).scrape_products(http, skus)]


async def test_a_product_read_again_keeps_the_identity_the_walk_gave_it() -> None:
    [answered] = await reread({"1": Response(200, text=product_page("1"))}, ["1/11"])

    [found] = answered.found
    assert (found.sku, found.category, found.url, found.price, found.list_price) == (
        "1/11",
        "Dept CATG1",
        f"{SITE}/articulo/1/arroz-1",
        Decimal("9.50"),
        Decimal(10),
    )


@pytest.mark.parametrize(
    "answer",
    [
        Response(404),
        Response(200, text=product_page("1", out=True)),
        Response(200, text=product_page("1", buyable=False)),
        Response(200, text=product_page("1", sku="other")),  # the variant is not sold any more
    ],
)
async def test_a_product_that_cannot_be_bought_is_gone(answer: Response) -> None:
    assert await reread({"1": answer}, ["1/11"]) == [Reread("tottus", [], ["1/11"])]


async def test_a_failed_reread_says_nothing_about_its_sku() -> None:
    pages = {"1": Response(403), "2": Response(200, text=product_page("2"))}

    [answered] = await reread(pages, ["1/11", "2/21"])

    assert ([p.sku for p in answered.found], answered.gone) == (["2/21"], [])


async def test_three_rereads_failing_in_a_row_give_the_store_up() -> None:
    pages = {i: Response(403) for i in ("1", "2", "3")}

    with pytest.raises(StoreUnavailable):
        await reread(pages, ["1/11", "2/21", "3/31"])


async def test_a_round_rereads_only_so_many_and_the_next_one_goes_on_with_the_rest() -> None:
    pages = {i: Response(200, text=product_page(i)) for i in ("1", "2", "3")}
    store = scraper(max_rereads=2)

    rounds = [await reread(pages, ["3/31", "1/11", "2/21"], using=store) for _ in range(3)]

    assert [[p.sku for r in answered for p in r.found] for answered in rounds] == [
        ["1/11", "2/21"],
        ["3/31", "1/11"],
        ["2/21", "3/31"],
    ]


def test_tottus_is_listed_once() -> None:
    assert [type(s) for s in STORES if s.name == "tottus"] == [FalabellaScraper]


async def test_a_sold_out_variant_comes_without_the_flag_and_does_not_break_the_page() -> None:
    page = product_page("1").replace(
        '"variants": [', '"variants": [{"id": "sold-out", "prices": []}, '
    )

    [answered] = await reread({"1": Response(200, text=page)}, ["1/11"])

    assert [p.sku for p in answered.found] == ["1/11"]
