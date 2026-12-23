from decimal import Decimal
from typing import Any

from pytest import MonkeyPatch

from src.scraping.stores import STORES
from src.scraping.stores.tests.saved_pages import read_saved_store

# Three real products of Plaza Vea's Tecnología department, in the order the store gave them.
TECNOLOGIA: dict[str, Any] = {"id": 678, "name": "Tecnología", "children": []}


def test_plaza_vea_is_the_first_store_scraped() -> None:
    assert [store.name for store in STORES] == [
        "plazavea",
        "oechsle",
        "promart",
        "tottus",
        "realplaza",
    ]


async def test_plaza_vea_is_read_by_discount_like_the_other_stores(
    monkeypatch: MonkeyPatch,
) -> None:
    found, seen = await read_saved_store(monkeypatch, "plazavea", TECNOLOGIA, "plazavea_page.json")

    assert [(p.store, p.sku, p.price, p.list_price) for p in found] == [
        ("plazavea", "102191577", Decimal(365), Decimal(4999)),
        ("plazavea", "100385792", Decimal(15), Decimal("109.9")),
        ("plazavea", "101939951", Decimal(1), Decimal("4.9")),
    ]
    searches = [r for r in seen if "category/tree" not in r.url.path]
    assert [(r.url.params["fq"], r.url.params["O"]) for r in searches] == [
        ("C:/678/", "OrderByBestDiscountDESC")
    ]


async def test_the_internal_departments_of_plaza_vea_are_still_not_read(
    monkeypatch: MonkeyPatch,
) -> None:
    internal: dict[str, Any] = {"id": 9, "name": "FLUJO COMPRA - NO INACTIVAR", "children": []}

    found, seen = await read_saved_store(monkeypatch, "plazavea", internal, "plazavea_page.json")

    assert found == []
    assert [r for r in seen if "category/tree" not in r.url.path] == []
