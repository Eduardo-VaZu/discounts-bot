from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook

from src.bot.offers_workbook import offers_workbook
from src.use_cases.products import ProductContract


def offer(name: str, price: str, list_price: str) -> ProductContract:
    return ProductContract(
        store="plazavea",
        name=name,
        category="Bebidas/Aguas",
        url=f"https://example.com/{name}",
        price=Decimal(price),
        list_price=Decimal(list_price),
    )


def read(data: bytes) -> list[tuple[object, ...]]:
    sheet = load_workbook(BytesIO(data)).worksheets[0]
    return [tuple(c.value for c in row) for row in sheet.iter_rows()]


def test_a_header_then_one_row_per_offer_in_the_order_given() -> None:
    data = offers_workbook([offer("A", "90", "120"), offer("B", "5", "10")])

    assert read(data) == [
        ("Tienda", "Categoría", "Producto", "Precio", "Precio regular", "Descuento", "Enlace"),
        ("plazavea", "Bebidas/Aguas", "A", 90, 120, 0.25, "https://example.com/A"),
        ("plazavea", "Bebidas/Aguas", "B", 5, 10, 0.5, "https://example.com/B"),
    ]


def test_the_header_has_a_filter_and_stays_in_view() -> None:
    sheet = load_workbook(BytesIO(offers_workbook([offer("A", "90", "120")]))).worksheets[0]

    assert sheet.auto_filter.ref == "A1:G2"
    assert sheet.freeze_panes == "A2"
