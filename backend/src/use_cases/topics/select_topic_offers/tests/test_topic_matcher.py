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


def product(price: str, category: str = "Tecnologia/Laptops", name: str = "TV") -> ScrapedProduct:
    return ScrapedProduct(
        store="plazavea",
        sku="1",
        name=name,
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


def test_a_license_is_in_no_topic_even_when_its_seller_filed_it_elsewhere() -> None:
    drives = "Tecnología/Almacenamiento/Memorias USB y Discos Duros"
    for name in (
        "Licencia Microsoft SQL Server",
        "Antivirus ESET Smart Security Premium 5PC 3 Años",
        "5 Licencias Microsoft Windows 10 Pro",
        "Autocue Software de teleprompter, licencia de 1 año en USB",
    ):
        assert not topic_takes(topic(1, 99), product("10", drives, name)), name


def test_a_product_that_only_mentions_windows_or_a_licensed_brand_stays() -> None:
    laptop = "Laptop Lenovo IdeaPad 15.6 Ryzen 5 Windows 11 Home"
    desk = "Escritorio Office Negro Amaderado"
    toy = "Pack 6 Carros Cars Rayo Mcqueen Con Licencia Goma Resistente"
    pencil_case = "Cartuchera Escolar Mickey Mouse Importado de Licencia"
    for name in (laptop, desk, toy, pencil_case):
        assert topic_takes(topic(1, 99), product("10", name=name)), name


def test_vitamins_and_supplements_are_in_no_topic() -> None:
    # Third-party sellers list them at half of a price they never had.
    for category in (
        "Supermercado/Mercado Saludable/Vitaminas/Vitaminas orgánicas",
        "Cuidado Personal y Salud/Vitaminas y Nutrición/Proteínas",
        "Deportes/Nutrición Deportiva/Suplementos Deportivos",
        "Wellness/Suplementación/Vitaminas en polvo",
    ):
        assert not topic_takes(topic(1, 99), product("10", category)), category


def test_a_cosmetic_with_vitamins_and_the_food_of_pets_stay() -> None:
    serum = product("10", "Belleza/Cuidado Facial/Sérum para el Rostro", "Sérum Vitamina C")
    dog = product("10", "Mascotas/Salud e higiene para perros/Vitaminas y suplementos para perros")

    assert topic_takes(topic(1, 99), serum)
    assert topic_takes(topic(1, 99), dog)


def test_a_category_word_matches_whatever_accents_the_store_writes() -> None:
    assert topic_takes(topic(categories=["tecnología"]), product("10", "Tecnologia"))
    assert topic_takes(topic(categories=["lacteos"]), product("10", "LÁCTEOS y Huevos"))
    assert topic_takes(topic(categories=["bebes y niños/"]), product("10", "Bebés y Niños"))


def test_a_word_that_ends_in_a_slash_is_a_whole_department() -> None:
    bedroom = topic(categories=["dormitorio/"])

    # Tottus saves the department alone, with nothing after it.
    assert topic_takes(bedroom, product("10", "Dormitorio"))
    assert topic_takes(bedroom, product("10", "Dormitorio/Almohadas"))
    assert not topic_takes(bedroom, product("10", "Muebles/Dormitorio/Camas"))
    assert not topic_takes(bedroom, product("10", "Dormitorio Infantil/Camas"))


def test_a_price_error_that_rounds_to_100_percent_is_the_best_offer_not_a_lost_one() -> None:
    tv = product("19").model_copy(update={"list_price": Decimal("4999")})

    assert topic_takes(topic(70, 99), tv)


def test_an_offer_that_saves_only_cents_is_in_no_topic() -> None:
    candy = product("1").model_copy(update={"list_price": Decimal("3.99")})

    assert not topic_takes(topic(1, 99), candy)  # 75% off, but it saves S/ 2.99
    assert topic_takes(topic(1, 99), candy.model_copy(update={"list_price": Decimal("4")}))


def test_the_price_range_leaves_out_its_low_edge_and_takes_its_high_one() -> None:
    cheap = topic(1, 99)
    cheap.above_price, cheap.max_price = Decimal(1), Decimal(5)

    taken = [p for p in ("0.90", "1", "1.01", "5", "5.01") if topic_takes(cheap, product(p))]

    assert taken == ["1.01", "5"]
