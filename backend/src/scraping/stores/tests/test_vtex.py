from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient, MockTransport, ReadTimeout, Request, Response

from src.scraping.store_scraper import Reread
from src.scraping.stores import vtex
from src.scraping.stores.vtex import StoreUnavailable, VtexScraper
from src.use_cases.products.sync_products import ScrapedProduct

BASE_URL = "https://www.plazavea.com.pe"
INTERNAL = frozenset({"O"})
TREE: list[dict[str, Any]] = [
    {
        "id": 2,
        "name": "Bebidas",
        "children": [
            {"id": 7, "name": "Gaseosas", "children": []},
            {"id": 8, "name": "Aguas", "children": []},
        ],
    },
    {"id": 3, "name": "Despensa", "children": []},
]


async def no_sleep(_seconds: float) -> None:
    """The pauses between requests and between retries are not waited for in a test."""


def scraper(pages_per_department: int | None = None, conditional_get: bool = False) -> VtexScraper:
    return VtexScraper(
        "plazavea",
        BASE_URL,
        pause_seconds=0,
        internal_departments=INTERNAL,
        pages_per_department=pages_per_department,
        conditional_get=conditional_get,
        sleep=no_sleep,
    )


def product(product_id: str, price: float, list_price: float, available: bool = True) -> Any:
    return {
        "productId": product_id,
        "productName": f"Gaseosa {product_id}",
        "link": f"https://www.plazavea.com.pe/gaseosa-{product_id}/p",
        "categories": ["/Bebidas/Gaseosas/Personales/", "/Bebidas/Gaseosas/", "/Bebidas/"],
        "items": [
            {
                "itemId": f"item-{product_id}",
                "images": [{"imageUrl": f"https://img.example.com/{product_id}.jpg?v=1"}],
                "sellers": [
                    {
                        "sellerId": "1",
                        "commertialOffer": {
                            "Price": price,
                            "ListPrice": list_price,
                            "IsAvailable": available,
                        },
                    }
                ],
            }
        ],
    }


def store_api(
    pages: dict[str, list[Any]],
    totals: dict[str, int] | None = None,
    seen: list[Request] | None = None,
) -> MockTransport:
    """The VTEX API: `pages` maps a category filter (`C:/2/7/`) to what that category holds;
    `seen` collects the requests it gets."""

    def answer(request: Request) -> Response:
        if seen is not None:
            seen.append(request)
        if "category/tree" in request.url.path:
            return Response(200, json=TREE)
        found = pages.get(request.url.params["fq"], [])
        start = int(request.url.params["_from"])
        total = (totals or {}).get(request.url.params["fq"], len(found))
        return Response(
            206,
            json=found[start : start + 50],
            headers={"resources": f"{start}-{start + 49}/{total}"},
        )

    return MockTransport(answer)


async def scrape_batches(
    pages: dict[str, list[Any]], totals: dict[str, int] | None = None
) -> list[list[ScrapedProduct]]:
    async with AsyncClient(transport=store_api(pages, totals)) as http:
        return [batch async for batch in scraper().scrape(http)]


async def scrape(pages: dict[str, list[Any]], totals: dict[str, int] | None = None) -> Any:
    return [p for batch in await scrape_batches(pages, totals) for p in batch]


async def test_a_discounted_product_keeps_both_prices_and_its_deepest_category() -> None:
    found = await scrape({"C:/2/": [product("1", 9.5, 10)]})

    assert [(p.store, p.sku, p.price, p.list_price, p.category) for p in found] == [
        ("plazavea", "1", Decimal("9.5"), Decimal(10), "Bebidas/Gaseosas/Personales")
    ]
    assert found[0].url == "https://www.plazavea.com.pe/gaseosa-1/p"


async def test_the_cart_link_adds_the_item_of_the_seller_that_sells_it() -> None:
    found = await scrape({"C:/2/": [product("1", 9, 10)]})

    assert found[0].cart_url == (
        "https://www.plazavea.com.pe/checkout/cart/add?sku=item-1&qty=1&seller=1&sc=1"
    )


async def test_the_cart_link_skips_the_items_and_sellers_that_cannot_be_bought() -> None:
    listing = product("1", 9, 10)
    buyable = listing["items"][0]["sellers"][0]
    buyable["sellerId"] = "2"
    unavailable = {
        "sellerId": "9",
        "commertialOffer": {"Price": 5, "ListPrice": 10, "IsAvailable": False},
    }
    listing["items"] = [
        {"itemId": "item-a", "images": [], "sellers": [unavailable]},
        {"itemId": "item-b", "images": [], "sellers": [unavailable, buyable]},
    ]

    found = await scrape({"C:/2/": [listing]})

    assert found[0].cart_url == (
        "https://www.plazavea.com.pe/checkout/cart/add?sku=item-b&qty=1&seller=2&sc=1"
    )
    assert found[0].price == Decimal(9)


async def test_a_no_break_space_in_the_link_is_encoded_so_the_link_works() -> None:
    spaced = product("1", 9, 10)
    spaced["link"] = "https://www.plazavea.com.pe/hey-fit\u00a0soda-lata/p"  # a no-break space

    found = await scrape({"C:/2/": [spaced]})

    assert found[0].url == "https://www.plazavea.com.pe/hey-fit%C2%A0soda-lata/p"


async def test_the_first_image_of_the_product_is_kept() -> None:
    found = await scrape({"C:/2/": [product("1", 9, 10)]})

    assert found[0].image_url == "https://img.example.com/1.jpg?v=1"


async def test_a_product_without_image_is_still_returned() -> None:
    bare = product("1", 9, 10)
    bare["items"][0]["images"] = []

    found = await scrape({"C:/2/": [bare]})

    assert [(p.sku, p.image_url) for p in found] == [("1", None)]


async def test_a_product_without_discount_is_still_returned() -> None:
    found = await scrape({"C:/2/": [product("1", 10, 10)]})

    assert [(p.price, p.list_price) for p in found] == [(Decimal(10), Decimal(10))]


async def test_a_list_price_below_the_price_is_read_as_no_discount() -> None:
    found = await scrape({"C:/2/": [product("1", 10, 0)]})

    assert [(p.price, p.list_price) for p in found] == [(Decimal(10), Decimal(10))]


async def test_an_unavailable_product_is_skipped() -> None:
    found = await scrape({"C:/2/": [product("1", 10, 12, available=False), product("2", 5, 6)]})

    assert [p.sku for p in found] == ["2"]


async def test_a_product_with_a_zero_price_is_skipped() -> None:
    assert await scrape({"C:/2/": [product("1", 0, 0)]}) == []


async def test_a_product_in_two_categories_is_returned_once() -> None:
    both = [product("1", 9, 10)]

    found = await scrape({"C:/2/": both, "C:/3/": both})

    assert [p.sku for p in found] == ["1"]


async def test_a_category_of_many_pages_is_read_to_the_end() -> None:
    many = [product(str(n), 9, 10) for n in range(120)]

    found = await scrape({"C:/2/": many})

    assert len(found) == 120


async def test_a_category_over_the_query_limit_is_read_through_its_children() -> None:
    found = await scrape(
        {"C:/2/": [product("top", 9, 10)], "C:/2/7/": [product("1", 9, 10)]},
        totals={"C:/2/": 3000},
    )

    assert sorted(p.sku for p in found) == ["1"]


async def test_a_failing_category_does_not_lose_the_others() -> None:
    def answer(request: Request) -> Response:
        if "category/tree" in request.url.path:
            return Response(200, json=TREE)
        if request.url.params["fq"] == "C:/2/":
            return Response(500)
        return Response(206, json=[product("1", 9, 10)], headers={"resources": "0-49/1"})

    async with AsyncClient(transport=MockTransport(answer)) as http:
        found = [p async for b in scraper().scrape(http) for p in b]

    assert [p.sku for p in found] == ["1"]


async def test_each_department_is_its_own_batch_with_no_repeats_and_no_empty_ones() -> None:
    batches = await scrape_batches(
        {"C:/2/": [product("1", 9, 10)], "C:/3/": [product("1", 9, 10), product("2", 8, 10)]}
    )

    assert [[p.sku for p in b] for b in batches] == [["1"], ["2"]]


async def test_a_department_with_nothing_to_save_gives_no_batch() -> None:
    assert await scrape_batches({}) == []


async def test_the_internal_departments_of_the_store_are_not_read() -> None:
    requested: list[str] = []

    def answer(request: Request) -> Response:
        if "category/tree" in request.url.path:
            return Response(
                200,
                json=[
                    {"id": 9, "name": "O", "children": []},
                    {"id": 3, "name": "Despensa", "children": []},
                ],
            )
        requested.append(request.url.params["fq"])
        return Response(206, json=[], headers={"resources": "0-49/0"})

    async with AsyncClient(transport=MockTransport(answer)) as http:
        _ = [b async for b in scraper().scrape(http)]

    assert requested == ["C:/3/"]


async def test_the_store_name_and_base_url_given_are_the_ones_the_products_carry() -> None:
    async with AsyncClient(transport=store_api({"C:/2/": [product("1", 9, 10)]})) as http:
        other = VtexScraper("oechsle", "https://www.oechsle.pe", pause_seconds=0)
        found = [p async for b in other.scrape(http) for p in b]

    assert other.name == "oechsle"
    assert found[0].store == "oechsle"
    assert found[0].cart_url is not None
    assert found[0].cart_url.startswith("https://www.oechsle.pe/checkout/cart/add?")


async def test_no_department_is_internal_unless_the_store_says_so() -> None:
    requested: list[str] = []

    def answer(request: Request) -> Response:
        if "category/tree" in request.url.path:
            return Response(200, json=[{"id": 9, "name": "O", "children": []}])
        requested.append(request.url.params["fq"])
        return Response(206, json=[], headers={"resources": "0-49/0"})

    async with AsyncClient(transport=MockTransport(answer)) as http:
        _ = [b async for b in VtexScraper("x", BASE_URL, pause_seconds=0).scrape(http)]

    assert requested == ["C:/9/"]


async def capped(
    pages: dict[str, list[Any]], cap: int, totals: dict[str, int] | None = None
) -> tuple[list[ScrapedProduct], list[Request]]:
    seen: list[Request] = []
    async with AsyncClient(transport=store_api(pages, totals, seen)) as http:
        found = [p async for b in scraper(cap).scrape(http) for p in b]
    return found, seen


def starts(seen: list[Request], filter_: str) -> list[int]:
    """The `_from` of each product request made for one category filter."""
    return [int(r.url.params["_from"]) for r in seen if r.url.params.get("fq") == filter_]


def cheap(count: int, first: int = 0, price: float = 7) -> list[Any]:
    return [product(str(n), price, 10) for n in range(first, first + count)]


async def test_a_capped_walk_asks_for_the_biggest_discounts_first() -> None:
    _, seen = await capped({"C:/2/": cheap(10)}, cap=2)
    _, full_seen = await scrape_seen({"C:/2/": cheap(10)})

    asked = [r for r in seen if "category/tree" not in r.url.path]
    assert {r.url.params["O"] for r in asked} == {"OrderByBestDiscountDESC"}
    assert "O" not in {k for r in full_seen for k in r.url.params}


async def scrape_seen(pages: dict[str, list[Any]]) -> tuple[list[ScrapedProduct], list[Request]]:
    seen: list[Request] = []
    async with AsyncClient(transport=store_api(pages, seen=seen)) as http:
        found = [p async for b in scraper().scrape(http) for p in b]
    return found, seen


async def test_a_capped_walk_reads_no_more_pages_than_its_cap() -> None:
    found, seen = await capped({"C:/2/": cheap(150)}, cap=2)

    assert starts(seen, "C:/2/") == [0, 50]
    assert len(found) == 100


async def test_a_capped_walk_stops_at_a_page_without_a_product_of_10_percent_or_more() -> None:
    page_one = cheap(50)
    page_two = cheap(50, first=50, price=9.5)  # 5% off: under the floor
    found, seen = await capped({"C:/2/": [*page_one, *page_two, *cheap(50, first=100)]}, cap=5)

    assert starts(seen, "C:/2/") == [0, 50]
    assert len(found) == 100  # the page that stopped it is still saved


async def test_a_capped_walk_saves_a_first_page_that_has_no_discount_and_stops() -> None:
    found, seen = await capped({"C:/2/": cheap(120, price=10)}, cap=5)

    assert starts(seen, "C:/2/") == [0]
    assert len(found) == 50


async def test_one_product_without_discount_does_not_stop_a_capped_walk() -> None:
    noisy = [product("flat", 10, 10), *cheap(49), *cheap(30, first=50)]

    found, seen = await capped({"C:/2/": noisy}, cap=5)

    assert starts(seen, "C:/2/") == [0, 50]
    assert len(found) == 80


async def test_a_capped_walk_reads_a_big_department_through_its_own_id_not_its_children() -> None:
    found, seen = await capped(
        {"C:/2/": cheap(200), "C:/2/7/": cheap(5, first=900)}, cap=2, totals={"C:/2/": 5000}
    )

    assert starts(seen, "C:/2/") == [0, 50]
    assert starts(seen, "C:/2/7/") == []
    assert len(found) == 100


async def test_a_capped_walk_stops_where_the_department_ends() -> None:
    found, seen = await capped({"C:/2/": cheap(70)}, cap=5)

    assert starts(seen, "C:/2/") == [0, 50]
    assert len(found) == 70


async def test_a_failing_department_does_not_lose_the_others_in_a_capped_walk() -> None:
    def answer(request: Request) -> Response:
        if "category/tree" in request.url.path:
            return Response(200, json=TREE)
        if request.url.params["fq"] == "C:/2/":
            return Response(500)
        return Response(206, json=[product("1", 7, 10)], headers={"resources": "0-49/1"})

    async with AsyncClient(transport=MockTransport(answer)) as http:
        found = [p async for b in scraper(2).scrape(http) for p in b]

    assert [p.sku for p in found] == ["1"]


def listings_api(known: dict[str, Any], seen: list[Request] | None = None) -> MockTransport:
    """The VTEX search asked by product ids: one `fq=productId:<id>` for each id."""

    def answer(request: Request) -> Response:
        if seen is not None:
            seen.append(request)
        ids = [fq.removeprefix("productId:") for fq in request.url.params.get_list("fq")]
        if any(i.startswith("fail") for i in ids):
            return Response(500)
        found = [known[i] for i in ids if i in known]
        return Response(206, json=found, headers={"resources": f"0-49/{len(found)}"})

    return MockTransport(answer)


async def reread_all(
    known: dict[str, Any], skus: list[str], seen: list[Request] | None = None
) -> list[Reread]:
    async with AsyncClient(transport=listings_api(known, seen)) as http:
        return [r async for r in scraper().scrape_products(http, skus)]


async def reread(
    known: dict[str, Any], skus: list[str], seen: list[Request] | None = None
) -> list[list[ScrapedProduct]]:
    """The products found, a list for each request that found any."""
    return [r.found for r in await reread_all(known, skus, seen) if r.found]


async def test_products_asked_by_sku_go_50_to_a_request() -> None:
    skus = [str(n) for n in range(120)]
    seen: list[Request] = []

    batches = await reread({s: product(s, 7, 10) for s in skus}, skus, seen)

    assert [len(r.url.params.get_list("fq")) for r in seen] == [50, 50, 20]
    assert {(r.url.params["_from"], r.url.params["_to"]) for r in seen} == {("0", "49")}
    assert [len(b) for b in batches] == [50, 50, 20]
    assert batches[0][0].store == "plazavea"
    assert batches[0][0].price == Decimal(7)


async def test_a_failing_request_loses_its_chunk_and_not_the_others() -> None:
    skus = ["fail1", *[str(n) for n in range(60)]]

    batches = await reread({str(n): product(str(n), 7, 10) for n in range(60)}, skus)

    assert [len(b) for b in batches] == [11]  # the second chunk; the first held the failing sku


async def test_a_sku_the_store_does_not_list_gives_no_product_and_no_empty_batch() -> None:
    assert await reread({}, ["gone"]) == []


async def test_no_skus_make_no_request() -> None:
    seen: list[Request] = []

    assert await reread({}, [], seen) == []
    assert seen == []


async def test_a_listing_with_no_category_is_not_reread() -> None:
    bare = product("1", 7, 10)
    bare["categories"] = []

    batches = await reread({"1": bare, "2": product("2", 7, 10)}, ["1", "2"])

    assert [[p.sku for p in b] for b in batches] == [["2"]]


def retrying(sleeps: list[float]) -> VtexScraper:
    async def sleep(seconds: float) -> None:
        sleeps.append(seconds)

    return VtexScraper(
        "plazavea", BASE_URL, pause_seconds=0, internal_departments=INTERNAL, sleep=sleep
    )


def scripted(
    answers: dict[str, list[Response | Exception]],
    seen: list[Request] | None = None,
    tree: list[dict[str, Any]] | None = None,
) -> MockTransport:
    """The store answers each category filter from its own list, in order; the last answer is
    repeated once the list runs out. An exception is raised like a network failure."""
    left = {fq: list(items) for fq, items in answers.items()}

    def answer(request: Request) -> Response:
        if seen is not None:
            seen.append(request)
        if "category/tree" in request.url.path:
            return Response(200, json=TREE if tree is None else tree)
        queue = left.get(request.url.params["fq"], [])
        result = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(result, Exception):
            raise result
        return result

    return MockTransport(answer)


def page(*listings: Any) -> Response:
    return Response(206, json=list(listings), headers={"resources": f"0-49/{len(listings)}"})


def departments(count: int) -> list[dict[str, Any]]:
    return [{"id": 10 + n, "name": f"Dep{n}", "children": []} for n in range(count)]


async def read_all(scraper_: VtexScraper, transport: MockTransport) -> list[ScrapedProduct]:
    async with AsyncClient(transport=transport) as http:
        return [p async for batch in scraper_.scrape(http) for p in batch]


async def test_a_429_is_retried_after_the_pause_the_store_asks_for() -> None:
    sleeps: list[float] = []
    api = scripted(
        {
            "C:/2/": [Response(429, headers={"Retry-After": "7"}), page(product("1", 7, 10))],
            "C:/3/": [page()],
        }
    )

    found = await read_all(retrying(sleeps), api)

    assert [p.sku for p in found] == ["1"]
    assert [s for s in sleeps if s] == [7.0]


async def test_a_5xx_is_retried_with_a_growing_pause() -> None:
    sleeps: list[float] = []
    api = scripted(
        {
            "C:/2/": [Response(503), Response(503), page(product("1", 7, 10))],
            "C:/3/": [page()],
        }
    )

    found = await read_all(retrying(sleeps), api)

    assert [p.sku for p in found] == ["1"]
    assert [s for s in sleeps if s] == [2.0, 4.0]


async def test_a_timeout_is_retried() -> None:
    api = scripted({"C:/2/": [ReadTimeout("slow"), page(product("1", 7, 10))], "C:/3/": [page()]})

    assert [p.sku for p in await read_all(retrying([]), api)] == ["1"]


async def test_a_request_that_keeps_failing_costs_its_department_and_not_the_others() -> None:
    seen: list[Request] = []
    api = scripted({"C:/2/": [Response(503)], "C:/3/": [page(product("9", 7, 10))]}, seen)

    found = await read_all(retrying([]), api)

    assert [p.sku for p in found] == ["9"]
    assert [r.url.params.get("fq") for r in seen].count("C:/2/") == 3  # the three attempts, no more


async def test_a_client_error_is_not_retried() -> None:
    seen: list[Request] = []
    api = scripted({"C:/2/": [Response(404)], "C:/3/": [page()]}, seen)

    await read_all(retrying([]), api)

    assert [r.url.params.get("fq") for r in seen].count("C:/2/") == 1


async def test_a_store_that_fails_three_departments_in_a_row_is_given_up() -> None:
    seen: list[Request] = []
    api = scripted(
        {
            "C:/10/": [page(product("1", 7, 10))],
            "C:/11/": [Response(503)],
            "C:/12/": [Response(503)],
            "C:/13/": [Response(503)],
            "C:/14/": [page(product("2", 7, 10))],
        },
        seen,
        departments(5),
    )
    got: list[list[ScrapedProduct]] = []

    async with AsyncClient(transport=api) as http:
        with pytest.raises(StoreUnavailable):
            async for batch in retrying([]).scrape(http):
                got.append(batch)

    assert [[p.sku for p in b] for b in got] == [["1"]]  # what was read before is kept
    assert "C:/14/" not in [r.url.params.get("fq") for r in seen]


async def test_a_department_that_reads_resets_the_count_of_failures_in_a_row() -> None:
    api = scripted(
        {
            "C:/10/": [Response(503)],
            "C:/11/": [page(product("1", 7, 10))],
            "C:/12/": [Response(503)],
            "C:/13/": [Response(503)],
            "C:/14/": [page(product("2", 7, 10))],
        },
        tree=departments(5),
    )

    assert [p.sku for p in await read_all(retrying([]), api)] == ["1", "2"]


async def test_a_listing_that_does_not_parse_costs_only_itself() -> None:
    broken = {"productId": "9"}  # no name, no link, no items
    api = scripted(
        {"C:/2/": [page(product("1", 7, 10), broken, product("2", 7, 10))], "C:/3/": [page()]}
    )

    assert [p.sku for p in await read_all(retrying([]), api)] == ["1", "2"]


async def test_a_listing_with_a_price_the_model_refuses_costs_only_itself() -> None:
    api = scripted(
        {"C:/2/": [page(product("1", 9.999, 20), product("2", 7, 10))], "C:/3/": [page()]}
    )

    assert [p.sku for p in await read_all(retrying([]), api)] == ["2"]


async def test_an_html_answer_costs_its_department_and_not_the_others() -> None:
    blocked = Response(200, text="<html>Access denied</html>")
    api = scripted({"C:/2/": [blocked], "C:/3/": [page(product("9", 7, 10))]})

    assert [p.sku for p in await read_all(retrying([]), api)] == ["9"]


async def test_a_page_without_its_total_costs_its_department_and_not_the_others() -> None:
    no_total = Response(206, json=[product("1", 7, 10)])
    api = scripted({"C:/2/": [no_total], "C:/3/": [page(product("9", 7, 10))]})

    assert [p.sku for p in await read_all(retrying([]), api)] == ["9"]


async def test_a_re_read_chunk_the_store_answers_badly_loses_only_itself() -> None:
    def answer(request: Request) -> Response:
        ids = [fq.removeprefix("productId:") for fq in request.url.params.get_list("fq")]
        if "bad" in ids:
            return Response(200, text="<html>Access denied</html>")
        return Response(206, json=[product(i, 7, 10) for i in ids])

    skus = ["bad", *[str(n) for n in range(60)]]
    async with AsyncClient(transport=MockTransport(answer)) as http:
        batches = [r.found async for r in scraper().scrape_products(http, skus)]

    assert [len(b) for b in batches] == [11]


async def test_a_sku_the_store_does_not_list_is_gone() -> None:
    results = await reread_all({"1": product("1", 7, 10)}, ["1", "2"])

    assert [(r.store, [p.sku for p in r.found], r.gone) for r in results] == [
        ("plazavea", ["1"], ["2"])
    ]


async def test_a_listed_product_with_nothing_to_buy_is_gone() -> None:
    sold_out = product("2", 7, 10, available=False)

    results = await reread_all({"1": product("1", 7, 10), "2": sold_out}, ["1", "2"])

    assert [(len(r.found), r.gone) for r in results] == [(1, ["2"])]


async def test_a_listing_without_category_is_neither_found_nor_gone() -> None:
    bare = product("1", 7, 10)
    bare["categories"] = []

    results = await reread_all({"1": bare}, ["1"])

    assert results == []


async def test_a_failing_request_says_nothing_about_its_skus() -> None:
    results = await reread_all({}, ["fail1"])

    assert results == []


def test_a_store_has_its_own_interval_only_when_it_was_given_one() -> None:
    assert VtexScraper("a", BASE_URL).interval_minutes is None
    assert VtexScraper("a", BASE_URL, interval_minutes=360).interval_minutes == 360


def etag_api(
    pages: dict[str, list[Any]], etags: dict[str, str], seen: list[Request]
) -> MockTransport:
    """A store that answers 304, with no body and no total, to the ETag it still holds. A test
    changes `pages` and `etags` between rounds. A filter with no ETag is answered without one."""

    def answer(request: Request) -> Response:
        if "category/tree" in request.url.path:
            return Response(200, json=TREE)
        seen.append(request)
        filter_ = request.url.params["fq"]
        etag = etags.get(filter_)
        if etag is not None and request.headers.get("If-None-Match") == etag:
            return Response(304)
        found = pages.get(filter_, [])
        start = int(request.url.params["_from"])
        headers = {"resources": f"{start}-{start + 49}/{len(found)}"}
        if etag is not None:
            headers["ETag"] = etag
        return Response(206, json=found[start : start + 50], headers=headers)

    return MockTransport(answer)


async def round_of(store: VtexScraper, http: AsyncClient) -> list[tuple[str, Decimal]]:
    return [(p.sku, p.price) async for batch in store.scrape(http) for p in batch]


def conditions(seen: list[Request], filter_: str = "C:/2/") -> list[str | None]:
    return [r.headers.get("If-None-Match") for r in seen if r.url.params["fq"] == filter_]


async def test_a_page_read_again_is_asked_with_its_etag_and_a_304_gives_the_same_products() -> None:
    seen: list[Request] = []
    store = scraper(conditional_get=True)
    api = etag_api({"C:/2/": [product("1", 9, 10)]}, {"C:/2/": '"a"'}, seen)

    async with AsyncClient(transport=api) as http:
        first = await round_of(store, http)
        second = await round_of(store, http)

    assert first == second == [("1", Decimal(9))]
    assert conditions(seen) == [None, '"a"']


async def test_a_page_that_changed_replaces_what_was_cached() -> None:
    seen: list[Request] = []
    pages = {"C:/2/": [product("1", 9, 10)]}
    etags = {"C:/2/": '"a"'}
    store = scraper(conditional_get=True)

    async with AsyncClient(transport=etag_api(pages, etags, seen)) as http:
        await round_of(store, http)
        pages["C:/2/"] = [product("1", 8, 10)]
        etags["C:/2/"] = '"b"'
        changed = await round_of(store, http)
        unchanged = await round_of(store, http)

    assert changed == unchanged == [("1", Decimal(8))]
    assert conditions(seen) == [None, '"a"', '"b"']


async def test_a_page_answered_without_an_etag_is_not_cached() -> None:
    seen: list[Request] = []
    etags = {"C:/2/": '"a"'}
    store = scraper(conditional_get=True)

    async with AsyncClient(
        transport=etag_api({"C:/2/": [product("1", 9, 10)]}, etags, seen)
    ) as http:
        await round_of(store, http)
        del etags["C:/2/"]
        await round_of(store, http)
        await round_of(store, http)

    assert conditions(seen) == [None, '"a"', None]


async def test_a_store_that_did_not_opt_in_never_asks_conditionally() -> None:
    seen: list[Request] = []
    store = scraper()
    api = etag_api({"C:/2/": [product("1", 9, 10)]}, {"C:/2/": '"a"'}, seen)

    async with AsyncClient(transport=api) as http:
        await round_of(store, http)
        await round_of(store, http)

    assert conditions(seen) == [None, None]


async def test_the_oldest_page_leaves_a_full_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(vtex, "MAX_CACHED_PAGES", 2)
    seen: list[Request] = []
    pages = {"C:/2/": cheap(51), "C:/3/": [product("x", 9, 10)]}
    store = scraper(conditional_get=True)

    async with AsyncClient(
        transport=etag_api(pages, {"C:/2/": '"a"', "C:/3/": '"c"'}, seen)
    ) as http:
        await round_of(store, http)
        seen.clear()
        await round_of(store, http)

    # Three pages, room for two: by the time each is asked again it has been dropped.
    assert [r.headers.get("If-None-Match") for r in seen] == [None, None, None]


def queued(replies: list[Response], seen: list[Request]) -> MockTransport:
    """Answers the pages of the Bebidas department with `replies`, in order."""

    def answer(request: Request) -> Response:
        if "category/tree" in request.url.path:
            return Response(200, json=TREE[:1])
        seen.append(request)
        return replies.pop(0)

    return MockTransport(answer)


def page_with_etag() -> Response:
    return Response(206, json=[product("1", 9, 10)], headers={"resources": "0-49/1", "ETag": '"a"'})


async def test_a_304_for_a_page_never_cached_is_asked_again() -> None:
    seen: list[Request] = []

    async with AsyncClient(transport=queued([Response(304), page_with_etag()], seen)) as http:
        found = await round_of(scraper(conditional_get=True), http)

    assert found == [("1", Decimal(9))]
    assert len(seen) == 2


async def test_a_retried_conditional_request_keeps_its_etag() -> None:
    seen: list[Request] = []
    store = scraper(conditional_get=True)
    replies = [page_with_etag(), Response(429), Response(304)]

    async with AsyncClient(transport=queued(replies, seen)) as http:
        await round_of(store, http)
        again = await round_of(store, http)

    assert again == [("1", Decimal(9))]
    assert [r.headers.get("If-None-Match") for r in seen] == [None, '"a"', '"a"']


async def test_the_re_read_of_open_offers_is_never_conditional() -> None:
    seen: list[Request] = []

    def answer(request: Request) -> Response:
        seen.append(request)
        return Response(200, json=[product("1", 9, 10)], headers={"ETag": '"a"'})

    store = scraper(conditional_get=True)
    async with AsyncClient(transport=MockTransport(answer)) as http:
        for _ in range(2):
            assert [batch async for batch in store.scrape_products(http, ["1"])]

    assert [r.headers.get("If-None-Match") for r in seen] == [None, None]
