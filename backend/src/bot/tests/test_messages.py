from decimal import Decimal

from src.bot.messages import (
    ended_text,
    offer_block,
    offers_text,
    offers_usage_text,
    photo_buttons,
    photo_caption,
    price_drops_text,
    products_text,
)
from src.use_cases.products import ProductContract
from src.use_cases.products.sync_products import PriceChange

TV = ProductContract(
    store="tienda",
    name="TV 55",
    category="Tecnologia/Televisores",
    url="https://example.com/1",
    price=Decimal("90"),
    list_price=Decimal("120"),
)


def drop(name: str, old: str, new: str) -> PriceChange:
    product = TV.model_copy(update={"name": name, "price": Decimal(new)})
    return PriceChange(product=product, old_price=Decimal(old))


def test_a_drop_shows_both_prices_and_the_percentage_off() -> None:
    text = price_drops_text([PriceChange(product=TV, old_price=Decimal("100"))])

    assert text == (
        "<b>Bajaron de precio</b>\n\n"
        '<b>-10%</b> TV 55\nS/ 90 <s>S/ 100</s> · <a href="https://example.com/1">tienda</a>'
    )


def test_a_product_with_a_cart_link_offers_to_add_it() -> None:
    cart = TV.model_copy(update={"cart_url": "https://example.com/cart?sku=1&qty=1"})

    text = offer_block(cart)

    assert text.endswith('· <a href="https://example.com/cart?sku=1&amp;qty=1">🛒 Agregar</a>')


def test_a_product_without_a_cart_link_offers_nothing_to_add() -> None:
    assert "Agregar" not in offer_block(TV)


def test_a_rise_is_not_told() -> None:
    assert price_drops_text([PriceChange(product=TV, old_price=Decimal("80"))]) is None


def test_many_drops_make_one_message_with_the_biggest_first_and_a_count_of_the_rest() -> None:
    changes = [drop(f"p{i}", "100", str(90 - i)) for i in range(12)]

    text = price_drops_text(changes)

    assert text is not None
    assert text.index("p11") < text.index("p7")
    assert "p3" not in text
    assert "y 4 bajadas más" in text


def test_a_long_name_is_cut_so_the_message_stays_under_the_telegram_limit() -> None:
    text = price_drops_text([drop("x" * 500, "100", "50")] * 8)

    assert text is not None
    assert len(text) < 4096


def test_a_search_result_without_discount_shows_only_its_price() -> None:
    plain = TV.model_copy(update={"list_price": Decimal("90")})

    assert products_text([plain]) == ('TV 55\nS/ 90 · <a href="https://example.com/1">tienda</a>')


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


def test_a_block_is_the_offer_block_alone() -> None:
    assert offer_block(TV) == (
        '<b>-25%</b> TV 55\nS/ 90 <s>S/ 120</s> · <a href="https://example.com/1">tienda</a>'
    )


def test_a_search_result_under_one_percent_off_shows_no_discount() -> None:
    cents = TV.model_copy(update={"price": Decimal("2.19"), "list_price": Decimal("2.20")})

    assert "-0%" not in products_text([cents])
    assert "<s>" not in products_text([cents])


def test_a_drop_under_one_percent_is_not_told() -> None:
    assert price_drops_text([drop("TV", "2.20", "2.19")]) is None


def test_a_photo_caption_shows_the_offer_without_links_the_buttons_already_carry() -> None:
    assert photo_caption(TV) == "<b>-25%</b> TV 55\nS/ 90 <s>S/ 120</s> · tienda"


def test_a_photo_caption_escapes_what_a_store_wrote() -> None:
    assert "&lt;b&gt;" in photo_caption(TV.model_copy(update={"name": "<b>TV"}))


def test_the_photo_buttons_open_the_product_and_add_it_to_the_cart() -> None:
    cart = TV.model_copy(update={"cart_url": "https://example.com/cart"})

    assert photo_buttons(TV) == [("Ver producto", "https://example.com/1")]
    assert photo_buttons(cart) == [
        ("Ver producto", "https://example.com/1"),
        ("🛒 Agregar", "https://example.com/cart"),
    ]


def test_a_record_low_says_so_in_the_block_and_in_the_photo_caption() -> None:
    low = TV.model_copy(update={"record_low": True})

    assert "S/ 90 <s>S/ 120</s> · 🔥 mínimo histórico · " in offer_block(low)
    assert photo_caption(low).endswith("· tienda · 🔥 mínimo histórico")
    assert "mínimo histórico" not in offer_block(TV)
    assert "mínimo histórico" not in photo_caption(TV)


def test_an_ended_offer_is_marked_in_place_and_the_others_stay_as_they_were() -> None:
    assert ended_text([("one", False), ("two", True)]) == "one\n\n❌ <b>Oferta terminada</b>\ntwo"
