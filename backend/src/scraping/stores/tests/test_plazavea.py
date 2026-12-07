from decimal import Decimal
from typing import Any

from httpx import AsyncClient, MockTransport, Request, Response

from src.scraping.stores.plazavea import PlazaVeaScraper
from src.use_cases.products.sync_products import ScrapedProduct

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


def store_api(pages: dict[str, list[Any]], totals: dict[str, int] | None = None) -> MockTransport:
    """The VTEX API: `pages` maps a category filter (`C:/2/7/`) to what that category holds."""

    def answer(request: Request) -> Response:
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
        return [batch async for batch in PlazaVeaScraper(pause_seconds=0).scrape(http)]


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
        found = [p async for b in PlazaVeaScraper(pause_seconds=0).scrape(http) for p in b]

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
        _ = [b async for b in PlazaVeaScraper(pause_seconds=0).scrape(http)]

    assert requested == ["C:/3/"]
