from decimal import Decimal

from src.bot.messages import (
    ended_text,
    excel_prompt_text,
    more_drops_text,
    no_offers_in_category_text,
    no_products_found_text,
    offer_text,
    offers_usage_text,
    photo_buttons,
    photo_caption,
)
from src.use_cases.products import ProductContract

TV = ProductContract(
    store="tienda",
    name="TV 55",
    category="Tecnologia/Televisores",
    url="https://example.com/1",
    price=Decimal("90"),
    list_price=Decimal("120"),
)


def test_a_product_with_a_cart_link_offers_to_add_it() -> None:
    cart = TV.model_copy(update={"cart_url": "https://example.com/cart?sku=1&qty=1"})

    text = offer_text(cart)

    assert text.endswith('· <a href="https://example.com/cart?sku=1&amp;qty=1">🛒 Agregar</a>')


def test_a_product_without_a_cart_link_offers_nothing_to_add() -> None:
    assert "Agregar" not in offer_text(TV)


def test_the_offers_usage_names_the_command() -> None:
    assert "/ofertas <categoría>" in offers_usage_text()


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

    assert "S/ 90 <s>S/ 120</s> · 🔥 mínimo histórico · " in offer_text(low)
    assert photo_caption(low).endswith("· tienda · 🔥 mínimo histórico")
    assert "mínimo histórico" not in offer_text(TV)
    assert "mínimo histórico" not in photo_caption(TV)


def test_an_ended_offer_is_marked_in_place_and_the_others_stay_as_they_were() -> None:
    assert ended_text([("one", False), ("two", True)]) == "one\n\n❌ <b>Oferta terminada</b>\ntwo"


def test_an_offer_text_shows_both_prices_the_percentage_off_and_its_links() -> None:
    assert offer_text(TV) == (
        '<b>-25%</b> TV 55\nS/ 90 <s>S/ 120</s> · <a href="https://example.com/1">tienda</a>'
    )


def test_an_offer_text_can_strike_another_price_than_the_regular_one() -> None:
    # A price drop shows the price the product had before, not the regular one.
    assert offer_text(TV, Decimal("100")).startswith("<b>-10%</b> TV 55\nS/ 90 <s>S/ 100</s>")


def test_a_product_without_discount_shows_only_its_price() -> None:
    plain = TV.model_copy(update={"list_price": Decimal("90")})

    assert offer_text(plain) == 'TV 55\nS/ 90 · <a href="https://example.com/1">tienda</a>'
    assert photo_caption(plain) == "TV 55\nS/ 90 · tienda"


def test_under_one_percent_off_shows_no_discount() -> None:
    cents = TV.model_copy(update={"price": Decimal("2.19"), "list_price": Decimal("2.20")})

    assert "-0%" not in offer_text(cents) and "<s>" not in offer_text(cents)
    assert "-0%" not in photo_caption(cents) and "<s>" not in photo_caption(cents)


def test_a_photo_caption_can_strike_another_price_than_the_regular_one() -> None:
    assert photo_caption(TV, Decimal("100")) == "<b>-10%</b> TV 55\nS/ 90 <s>S/ 100</s> · tienda"


def test_an_offer_text_escapes_the_html_of_the_name() -> None:
    odd = TV.model_copy(update={"name": "TV <b>55</b> & co"})

    assert "TV &lt;b&gt;55&lt;/b&gt; &amp; co" in offer_text(odd)


def test_a_long_name_is_cut_so_one_offer_stays_far_under_the_telegram_limit() -> None:
    assert len(offer_text(TV.model_copy(update={"name": "x" * 500}))) < 400


def test_the_empty_answers_say_what_was_not_found() -> None:
    assert no_offers_in_category_text() == "No encontré ofertas en esa categoría."
    assert no_products_found_text() == "No encontré productos con ese nombre."


def test_the_rest_of_the_drops_are_counted_and_the_excel_is_offered() -> None:
    assert more_drops_text(4) == "y 4 bajadas más: /categorias"
    assert "Excel" in excel_prompt_text("bebidas") and "bebidas" in excel_prompt_text("bebidas")
