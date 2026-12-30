"""The topics `/tema base` creates in a forum group: one per rubro of the catalog, one for the
deepest discounts and two for the lowest prices. Every word is a whole department (it ends in a
slash), written as its store writes it but with no accents, and is in one rubro only, so an offer
never lands in two. Oechsle's "Supermercado" also holds cleaning, personal care and car products,
so its parts are listed one by one."""

from dataclasses import dataclass
from decimal import Decimal

# In soles. The offers up to these prices go to the topic of their price, whatever their discount
# and category, and every other topic starts over the last one.
ONE_SOL, FIVE_SOLES = Decimal(1), Decimal(5)


@dataclass(frozen=True)
class BaseTopic:
    name: str
    min_percent: int
    max_percent: int
    # Empty: every category.
    categories: tuple[str, ...]
    # Over the first and up to the second; None: no limit.
    above_price: Decimal = FIVE_SOLES
    max_price: Decimal | None = None


# The deepest discounts go to their own topic and the rubros take the rest, so an offer lands in
# one of them and not in two.
REMATES_FROM = 70


def rubro(name: str, *departments: str) -> BaseTopic:
    return BaseTopic(name, 10, REMATES_FROM - 1, tuple(f"{d}/" for d in departments))


BASE_TOPICS = (
    BaseTopic("ERRORES & REMATES", REMATES_FROM, 99, ()),
    BaseTopic("TODO A S/ 1", 10, 99, (), above_price=Decimal(0), max_price=ONE_SOL),
    BaseTopic("DE S/ 1 A S/ 5", 10, 99, (), above_price=ONE_SOL, max_price=FIVE_SOLES),
    rubro(
        "TECNOLOGÍA & GAMING",
        "tecnologia",
        "smarthome y domotica",
        "jugueteria",
        "juguetes y juegos",
    ),
    rubro(
        "HOGAR & ELECTRO",
        "electrohogar",
        "electricidad",
        "iluminacion",
        "mejoramiento del hogar",
        "decohogar",
        "deco hogar",
        "muebles",
        "dormitorio",
        "cocina",
        "bano",
        "bazar",
        "menaje y organizacion",
        "organizacion",
        "navidad",
        "terraza y aire libre",
        "terrazas",
        "aire libre",
        "jardineria",
        "ferreteria",
        "gasfiteria",
        "herramientas",
        "construccion",
        "ceramicos y pisos",
        "pinturas y acabados",
    ),
    rubro(
        "BELLEZA & PERFUMES",
        "belleza",
        "belleza y accesorios",
        "belleza y cuidado personal",
        "mia beauty bar",
        "dermatologia",
        "cuidado personal",
        "cuidado personal y salud",
        "cuidado capilar",
        "salud",
        "salud y bienestar",
        "wellness",
        "supermercado/higiene y salud",
    ),
    rubro(
        "MODA & CALZADO",
        "moda",
        "moda mujer",
        "moda hombre",
        "moda infantil",
        "vestuario",
        "calzado",
        "zapatillas",
        "zapatos",
    ),
    rubro(
        "COMIDA & SUPER",
        "abarrotes",
        "bebidas",
        "bebidas alcoholicas",
        "cervezas",
        "vinos, licores y cervezas",
        "desayunos",
        "lacteos",
        "lacteos y huevos",
        "huevos y fiambres",
        "quesos y fiambres",
        "panaderia",
        "panaderia y pasteleria",
        "panaderia pasteleria y reposteria",
        "mercado saludable",
        "frutas y verduras",
        "carnes",
        "carnes, aves y pescados",
        "parrilla",
        "congelados",
        "productos congelados",
        "platos preparados",
        "pollo rostizado y comidas preparadas",
        "comida",
        "snacks",
        "confiteria",
        "supermercado/licores y bebidas",
        "supermercado/jugos y bebidas",
        "supermercado/reposteria y canasta",
        "supermercado/lacteos y huevos",
        "supermercado/confiteria",
        "supermercado/mercado saludable",
        "supermercado/cenas navidenas",
        "marca tottus",
        "novedades",
        "packs",
    ),
    rubro(
        "OTROS & VARIOS",
        "bebe e infantil",
        "bebes y ninos",
        "mundo bebe",
        "mundo ninos",
        "infantil",
        "accesorios",
        "accesorios para ninos",
        "deportes",
        "deportes y aire libre",
        "instrumentos musicales",
        "libreria y oficina",
        "libreria y utiles de oficina",
        "oficina y escolar",
        "mascotas",
        "mundo mascotas",
        "automotriz",
        "supermercado/automotor",
        "limpieza",
        "supermercado/limpieza",
        "autoliquidables",
        "promociones",
    ),
)
