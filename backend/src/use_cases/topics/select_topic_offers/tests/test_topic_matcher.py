from decimal import Decimal

from src.persistency.models import Topic
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.select_topic_offers.topic_matcher import topic_takes


def topic(low: int = 80, high: int = 99, categories: list[str] | None = None) -> Topic:
    return Topic(
        chat_id=1,
        thread_id=2,
        name="t",
        min_percent=low,
        max_percent=high,
        categories=categories or [],
    )


def product(price: str, category: str = "Tecnologia/Laptops") -> ScrapedProduct:
    return ScrapedProduct(
        store="plazavea",
        sku="1",
        name="TV",
        url="https://example.com/1",
        category=category,
        price=Decimal(price),
        list_price=Decimal("100"),
    )


def test_the_discount_is_rounded_like_the_text_the_bot_shows() -> None:
    # 20.4 off the 100 is 79.6%, which the bot shows as -80%: it belongs to the 80 topic.
    assert topic_takes(topic(80, 99), product("20.40"))
    assert not topic_takes(topic(80, 99), product("20.60"))


def test_a_category_word_matches_inside_the_path_ignoring_case() -> None:
    assert topic_takes(topic(categories=["LAPTOPS"]), product("10"))
    assert topic_takes(topic(categories=["bebidas", "tecno"]), product("10"))
    assert not topic_takes(topic(categories=["bebidas"]), product("10"))


def test_a_product_without_discount_is_in_no_topic() -> None:
    assert not topic_takes(topic(1, 99), product("100"))


def test_software_licenses_are_in_no_topic() -> None:
    # Third-party sellers list license keys at 70% off; they are not offers worth publishing.
    for category in ("Tecnología/Cómputo/Software", "Tecnología/Computo/Software"):
        assert not topic_takes(topic(1, 99), product("10", category))
        assert not topic_takes(topic(categories=["tecnolog"]), product("10", category))
    # Only the software category: its neighbours and look-alikes stay.
    assert topic_takes(topic(1, 99), product("10", "Tecnología/Cómputo/Laptops"))
    assert topic_takes(topic(1, 99), product("10", "Software Libre/Libros"))
