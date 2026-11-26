from decimal import Decimal

from src.bot.messages import (
    categories_text,
    offer_caption,
    offers_text,
    offers_usage_text,
    price_change_text,
    products_text,
)
from src.use_cases.products import CategoryContract, ProductContract
from src.use_cases.products.sync_products import PriceChange

TV = ProductContract(
    store="tienda",
    name="TV 55",
    url="https://example.com/1",
    price=Decimal("90"),
    list_price=Decimal("120"),
)


def test_a_lower_price_reads_as_a_drop() -> None:
    text = price_change_text(PriceChange(product=TV, old_price=Decimal("100")))

    assert text.startswith("tienda: TV 55 bajó de S/ 100 a S/ 90")


def test_a_higher_price_reads_as_a_rise() -> None:
    assert "subió" in price_change_text(PriceChange(product=TV, old_price=Decimal("80")))


def test_no_products_says_so() -> None:
    assert products_text([]) == "No encontré productos con ese nombre."


def test_an_offer_shows_both_prices_and_the_percentage_off() -> None:
    assert offers_text([TV]) == (
        '<b>-25%</b> TV 55\nS/ 90 <s>S/ 120</s> · <a href="https://example.com/1">tienda</a>'
    )


def test_offers_are_separated_by_a_blank_line() -> None:
    assert offers_text([TV, TV]).count("\n\n") == 1


def test_an_offer_escapes_the_html_of_the_name() -> None:
    odd = TV.model_copy(update={"name": "TV <b>55</b> & co"})

    assert "TV &lt;b&gt;55&lt;/b&gt; &amp; co" in offers_text([odd])


def test_no_offers_says_so() -> None:
    assert offers_text([]) == "No encontré ofertas en esa categoría."


def test_the_offers_usage_names_the_command() -> None:
    assert "/ofertas <categoría>" in offers_usage_text()


def test_a_caption_is_the_offer_block_alone() -> None:
    assert offer_caption(TV) == (
        '<b>-25%</b> TV 55\nS/ 90 <s>S/ 120</s> · <a href="https://example.com/1">tienda</a>'
    )


def test_the_categories_list_each_department_with_its_offers() -> None:
    text = categories_text(
        [CategoryContract(name="Bebidas", offers=3), CategoryContract(name="Packs", offers=1)]
    )

    assert text == (
        "Categorías con ofertas:\nBebidas (3)\nPacks (1)\n\n"
        "Usa /ofertas <categoría>, por ejemplo /ofertas bebidas"
    )


def test_no_categories_says_so() -> None:
    assert categories_text([]) == "Todavía no hay ofertas guardadas."
