import re
from datetime import datetime
from decimal import Decimal

from src.bot.messages import (
    TELEGRAM_TEXT_LIMIT,
    digest_line,
    digest_text,
    digest_title,
    ended_line,
    ended_text,
    excel_prompt_text,
    more_drops_text,
    no_offers_in_category_text,
    no_products_found_text,
    offer_text,
    offers_usage_text,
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


def test_a_product_with_a_cart_link_ends_its_line_with_the_cart_icon_as_a_link() -> None:
    cart = TV.model_copy(update={"cart_url": "https://example.com/cart?sku=1&qty=1"})

    assert offer_text(cart).endswith(
        '<a href="https://example.com/1">TV 55</a>'
        ' <a href="https://example.com/cart?sku=1&amp;qty=1">🛒</a>'
    )


def test_a_product_without_a_cart_link_has_no_cart_icon() -> None:
    assert "🛒" not in offer_text(TV)


def test_the_offers_usage_names_the_command() -> None:
    assert "/ofertas <categoría>" in offers_usage_text()


def test_a_record_low_says_so_at_the_end_of_the_line() -> None:
    low = TV.model_copy(update={"record_low": True})

    assert offer_text(low).endswith("TV 55</a> · 🔥 mínimo histórico")
    assert "mínimo histórico" not in offer_text(TV)


def test_an_ended_offer_is_marked_in_place_and_the_others_stay_as_they_were() -> None:
    assert ended_text([("one", False), ("two", True)]) == "one\n\n❌ <b>Oferta terminada</b>\ntwo"


def test_an_offer_is_the_store_on_top_then_the_price_the_discount_and_the_linked_name() -> None:
    assert offer_text(TV) == (
        '🛍 <b>TIENDA</b>\nS/ 90 <s>S/ 120</s> ▼25% <a href="https://example.com/1">TV 55</a>'
    )


def test_an_offer_text_can_strike_another_price_than_the_regular_one() -> None:
    # A price drop shows the price the product had before, not the regular one.
    assert "S/ 90 <s>S/ 100</s> ▼10% " in offer_text(TV, Decimal("100"))


def test_a_product_without_discount_shows_only_its_price() -> None:
    plain = TV.model_copy(update={"list_price": Decimal("90")})

    assert offer_text(plain) == ('🛍 <b>TIENDA</b>\nS/ 90 <a href="https://example.com/1">TV 55</a>')


def test_under_one_percent_off_shows_no_discount() -> None:
    cents = TV.model_copy(update={"price": Decimal("2.19"), "list_price": Decimal("2.20")})

    assert "▼" not in offer_text(cents) and "<s>" not in offer_text(cents)


def test_the_store_shows_in_capitals_on_top_and_is_escaped() -> None:
    odd = TV.model_copy(update={"store": "a<b>"})

    assert offer_text(odd).startswith("🛍 <b>A&lt;B&gt;</b>\n")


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


def test_a_digest_is_its_title_and_the_offers_under_the_name_of_each_store() -> None:
    title = digest_title("TECNOLOGÍA & GAMING", datetime(2026, 12, 29, 10, 0), 3)

    text = digest_text(title, [("plazavea", "a"), ("plazavea", "b"), ("oechsle", "c")])

    assert text == (
        "💻 <b>TECNOLOGÍA &amp; GAMING</b> · 10:00 · 3 ofertas\n\n"
        "🟡 <b>Plaza Vea</b>\na\nb\n\n"
        "🔴 <b>Oechsle</b>\nc"
    )


def test_a_digest_of_a_topic_and_a_store_with_no_icon_still_reads() -> None:
    title = digest_title("80 a 99% Tecno", datetime(2026, 12, 29, 8, 5), 1)

    assert title == "🏷 <b>80 a 99% Tecno</b> · 08:05 · 1 oferta"
    assert "🛍 <b>TIENDA</b>\n" in digest_text(title, [("tienda", "a")])


def test_a_digest_line_is_the_discount_the_prices_the_linked_name_and_the_cart() -> None:
    tv = TV.model_copy(
        update={
            "price": Decimal("1049.00"),
            "list_price": Decimal("2499.90"),
            "cart_url": "https://example.com/cart?a=1&b=2",
            "record_low": True,
        }
    )

    assert digest_line(tv) == (
        "<b>▼58%</b> S/ 1,049 (antes 2,499.90) "
        '<a href="https://example.com/1">TV 55</a> '
        '<a href="https://example.com/cart?a=1&amp;b=2">🛒</a> · 🔥 mínimo histórico'
    )


def test_an_ended_offer_of_a_digest_is_struck_in_its_line() -> None:
    assert ended_line("a") == "❌ <s>a</s>"


def test_a_full_digest_with_every_offer_ended_fits_in_one_telegram_message() -> None:
    long = TV.model_copy(
        update={
            "name": "x" * 500,
            "price": Decimal("12345.67"),
            "list_price": Decimal("98765.43"),
            "cart_url": "https://example.com/cart",
            "record_low": True,
        }
    )
    lines = [(f"tienda{n // 4}", ended_line(digest_line(long))) for n in range(20)]  # 5 stores

    text = digest_text(digest_title("x" * 128, datetime(2026, 12, 29, 10, 0), 20), lines)

    # Telegram counts the text without its tags, and formats at most 100 pieces of a message.
    assert len(re.sub(r"<[^>]+>", "", text).encode("utf-16-le")) // 2 <= TELEGRAM_TEXT_LIMIT
    assert len(re.findall(r"<(?:a|b|s)\b", text)) <= 100
