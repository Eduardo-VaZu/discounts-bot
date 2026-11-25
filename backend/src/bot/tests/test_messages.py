from decimal import Decimal

from src.bot.messages import price_change_text, products_text
from src.use_cases.products import ProductContract
from src.use_cases.products.sync_products import PriceChange

TV = ProductContract(store="tienda", name="TV 55", url="https://example.com/1", price=Decimal("90"))


def test_a_lower_price_reads_as_a_drop() -> None:
    text = price_change_text(PriceChange(product=TV, old_price=Decimal("100")))

    assert text.startswith("tienda: TV 55 bajó de S/ 100 a S/ 90")


def test_a_higher_price_reads_as_a_rise() -> None:
    assert "subió" in price_change_text(PriceChange(product=TV, old_price=Decimal("80")))


def test_no_products_says_so() -> None:
    assert products_text([]) == "No encontré productos con ese nombre."
