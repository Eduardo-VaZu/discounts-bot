from decimal import Decimal
from typing import Any

from pytest import MonkeyPatch

from src.scraping.stores import STORES
from src.scraping.stores.tests.saved_pages import read_saved_store

# Three real products of Promart: two of its Herramientas department by discount, and one
# with no discount.
HERRAMIENTAS: dict[str, Any] = {"id": 17, "name": "Herramientas", "children": []}


def test_promart_is_scraped_after_oechsle() -> None:
    assert [store.name for store in STORES] == [
        "plazavea",
        "oechsle",
        "promart",
        "tottus",
        "realplaza",
    ]


async def test_promart_products_keep_both_prices_and_a_product_without_discount_is_saved(
    monkeypatch: MonkeyPatch,
) -> None:
    found, _ = await read_saved_store(monkeypatch, "promart", HERRAMIENTAS, "promart_page.json")

    assert [(p.store, p.sku, p.price, p.list_price) for p in found] == [
        ("promart", "1001610856", Decimal("29.99"), Decimal("128.99")),
        ("promart", "1001602690", Decimal("9.9"), Decimal(36)),
        ("promart", "17710", Decimal("2.5"), Decimal("2.5")),
    ]
    assert found[0].category == "Herramientas/Herramientas manuales/Cuchillas y navajas"
    assert found[0].cart_url == (
        "https://www.promart.pe/checkout/cart/add?sku=1001844963&qty=1&seller=MULTIBOXPERU&sc=1"
    )


async def test_promart_is_read_by_discount_with_the_legacy_order(
    monkeypatch: MonkeyPatch,
) -> None:
    _, seen = await read_saved_store(monkeypatch, "promart", HERRAMIENTAS, "promart_page.json")

    searches = [r for r in seen if "category/tree" not in r.url.path]
    assert [(r.url.params["fq"], r.url.params["O"]) for r in searches] == [
        ("C:/17/", "OrderByBestDiscountDESC")
    ]
