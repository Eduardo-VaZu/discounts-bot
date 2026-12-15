"""The topics `/tema base` creates in a forum group, one per rubro of the catalog. The matcher
looks for each word inside the whole category path, lowercase, so a word that is also a
subcategory elsewhere ends in a slash and only matches a top-level category."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BaseTopic:
    name: str
    min_percent: int
    max_percent: int
    # Empty: every category.
    categories: tuple[str, ...]


# The deepest discounts go to their own topic and the rubros take the rest, so an offer lands in
# one of them and not in two.
REMATES_FROM = 70

BASE_TOPICS = (
    BaseTopic("ERRORES & REMATES", REMATES_FROM, 99, ()),
    BaseTopic("TECNOLOGÍA & GAMING", 10, REMATES_FROM - 1, ("tecnología", "juguetes y juegos")),
    BaseTopic(
        "HOGAR & ELECTRO",
        10,
        REMATES_FROM - 1,
        (
            "electrohogar",
            "mejoramiento del hogar",
            "decohogar",
            "muebles",
            "dormitorio/",
            "terraza y aire libre",
        ),
    ),
    BaseTopic("BELLEZA & PERFUMES", 10, REMATES_FROM - 1, ("belleza", "cuidado personal y salud")),
    BaseTopic(
        "MODA & CALZADO",
        10,
        REMATES_FROM - 1,
        (
            "vestuario",
            "calzado",
            "zapatillas",
            "zapatos",
            "moda mujer",
            "moda hombre",
            "moda infantil",
        ),
    ),
    BaseTopic(
        "COMIDA & SUPER",
        10,
        REMATES_FROM - 1,
        (
            "abarrotes",
            "bebidas",
            "vinos, licores",
            "desayunos",
            "lácteos",
            "panadería",
            "mercado saludable",
            "quesos y fiambres",
            "frutas y verduras",
            "carnes, aves",
            "congelados",
            "comidas preparadas",
        ),
    ),
    BaseTopic(
        "OTROS & VARIOS",
        10,
        REMATES_FROM - 1,
        (
            "bebé e infantil",
            "deportes",
            "librería y oficina",
            "mascotas",
            "automotriz",
            "limpieza/",
            "accesorios/",
        ),
    ),
)
