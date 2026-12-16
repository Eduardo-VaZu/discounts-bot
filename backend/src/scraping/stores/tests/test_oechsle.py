from decimal import Decimal
from typing import Any

from pytest import MonkeyPatch

from src.scraping.stores import STORES
from src.scraping.stores.tests.saved_pages import read_saved_store

# Three real products of Oechsle's Tecnologia department, in the order the store gave them.
TECNOLOGIA: dict[str, Any] = {"id": 160, "name": "Tecnologia", "children": []}


def test_oechsle_is_scraped_after_plaza_vea() -> None:
    assert [store.name for store in STORES][:2] == ["plazavea", "oechsle"]


async def test_oechsle_products_keep_both_prices_and_the_seller_that_sells_them(
    monkeypatch: MonkeyPatch,
) -> None:
    found, _ = await read_saved_store(monkeypatch, "oechsle", TECNOLOGIA, "oechsle_page.json")

    assert [(p.store, p.sku, p.price, p.list_price) for p in found] == [
        ("oechsle", "1001889555", Decimal(365), Decimal(4999)),
        ("oechsle", "1001318615", Decimal(1), Decimal("12.9")),
        ("oechsle", "1000221336", Decimal("27.9"), Decimal(232)),
    ]
    assert found[0].category == "Tecnologia/Accesorios de Cómputo/Accesorios"
    assert found[0].image_url is not None
    assert found[0].cart_url == (
        "https://www.oechsle.pe/checkout/cart/add?sku=1001836668&qty=1&seller=Tecnodrome&sc=1"
    )


async def test_oechsle_is_read_by_discount_and_a_short_department_takes_one_request(
    monkeypatch: MonkeyPatch,
) -> None:
    _, seen = await read_saved_store(monkeypatch, "oechsle", TECNOLOGIA, "oechsle_page.json")

    searches = [r for r in seen if "category/tree" not in r.url.path]
    assert [(r.url.params["fq"], r.url.params["O"]) for r in searches] == [
        ("C:/160/", "OrderByBestDiscountDESC")
    ]
