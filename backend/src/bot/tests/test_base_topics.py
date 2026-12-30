from decimal import Decimal

from src.bot.base_topics import BASE_TOPICS
from src.bot.topic_args import LABEL_MAX
from src.persistency.models import Topic
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.topics.select_topic_offers.topic_matcher import topic_takes


def test_every_base_topic_has_a_valid_range_and_a_name_telegram_accepts() -> None:
    for base in BASE_TOPICS:
        assert 1 <= base.min_percent <= base.max_percent <= 99
        assert 0 < len(base.name) <= LABEL_MAX


def test_base_topic_names_are_unique() -> None:
    names = [b.name for b in BASE_TOPICS]
    assert len(set(names)) == len(names)


def test_the_words_are_lowercase_because_the_matcher_lowercases_the_category() -> None:
    for base in BASE_TOPICS:
        assert all(word == word.lower() for word in base.categories)


def product(category: str, price: str, list_price: str = "100") -> ScrapedProduct:
    return ScrapedProduct(
        store="plazavea",
        sku="1",
        name="x",
        category=category,
        url="https://x",
        price=Decimal(price),
        list_price=Decimal(list_price),
    )


def takers(offer: ScrapedProduct) -> list[str]:
    return [
        b.name
        for b in BASE_TOPICS
        if topic_takes(
            Topic(
                chat_id=1,
                thread_id=1,
                name=b.name,
                min_percent=b.min_percent,
                max_percent=b.max_percent,
                categories=list(b.categories),
                above_price=b.above_price,
                max_price=b.max_price,
            ),
            offer,
        )
    ]


def test_a_deep_offer_goes_to_remates_and_a_normal_one_to_its_rubro() -> None:
    assert takers(product("Tecnología/Televisores", "20")) == ["ERRORES & REMATES"]
    assert takers(product("Tecnología/Televisores", "60")) == ["TECNOLOGÍA & GAMING"]
    assert takers(product("Belleza/Perfumes", "60")) == ["BELLEZA & PERFUMES"]
    assert takers(product("Calzado/Zapatillas", "60")) == ["MODA & CALZADO"]
    assert takers(product("Abarrotes/Arroz", "60")) == ["COMIDA & SUPER"]
    assert takers(product("Mascotas/Perros", "60")) == ["OTROS & VARIOS"]
    assert takers(product("Muebles/Sofás", "60")) == ["HOGAR & ELECTRO"]


def test_the_cheapest_offers_go_to_the_topic_of_their_price_and_to_no_other() -> None:
    for price, list_price, name in (
        ("0.90", "100", "TODO A S/ 1"),
        ("1", "4", "TODO A S/ 1"),
        ("1.01", "100", "DE S/ 1 A S/ 5"),
        ("5", "10", "DE S/ 1 A S/ 5"),
        ("5.01", "100", "ERRORES & REMATES"),
        ("5.01", "10", "COMIDA & SUPER"),
    ):
        assert takers(product("Abarrotes/Arroz", price, list_price)) == [name], price


def test_a_word_that_is_also_in_a_subcategory_does_not_pull_the_offer_into_two_topics() -> None:
    # "limpieza facial" is Belleza, not the Limpieza rubro of OTROS & VARIOS.
    assert takers(product("Belleza/Cuidado Facial/Limpieza Facial", "60")) == ["BELLEZA & PERFUMES"]


def test_the_departments_of_every_store_have_a_topic() -> None:
    # As the stores name them (2026-12-29): Tottus with no path, Oechsle often with no accents.
    for category, name in (
        ("Tecnologia", "TECNOLOGÍA & GAMING"),
        ("Juguetería", "TECNOLOGÍA & GAMING"),
        ("Dormitorio", "HOGAR & ELECTRO"),
        ("Menaje y Organización", "HOGAR & ELECTRO"),
        ("Ferretería/Tornillos", "HOGAR & ELECTRO"),
        ("Gasfiteria/Griferia", "HOGAR & ELECTRO"),
        ("Deco Hogar/Cojines", "HOGAR & ELECTRO"),
        ("Dermatología/Facial", "BELLEZA & PERFUMES"),
        ("Cuidado Capilar", "BELLEZA & PERFUMES"),
        ("Moda/Mujer", "MODA & CALZADO"),
        ("Comida", "COMIDA & SUPER"),
        ("Snacks", "COMIDA & SUPER"),
        ("Lacteos", "COMIDA & SUPER"),
        ("Supermercado/Licores Y Bebidas/Pisco", "COMIDA & SUPER"),
        ("Supermercado/Repostería Y Canasta/Panetones", "COMIDA & SUPER"),
        ("Supermercado/Confiteria/Chocolates", "COMIDA & SUPER"),
        ("Supermercado/Mercado Saludable/Productos Orgánicos", "COMIDA & SUPER"),
        ("Supermercado/Limpieza/Limpieza del Hogar", "OTROS & VARIOS"),
        ("Supermercado/Automotor/Accesorios para Autos", "OTROS & VARIOS"),
        ("Supermercado/Higiene y Salud/Afeitado", "BELLEZA & PERFUMES"),
        ("Limpieza", "OTROS & VARIOS"),
        ("Infantil/Jugueteria", "OTROS & VARIOS"),
        ("Bebés y Niños", "OTROS & VARIOS"),
        ("Oficina y escolar/Cuadernos", "OTROS & VARIOS"),
    ):
        assert takers(product(category, "60")) == [name], category
