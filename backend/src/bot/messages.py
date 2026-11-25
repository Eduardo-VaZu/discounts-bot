"""Every text the bot and the notifications send, in one place."""

from collections.abc import Sequence

from src.use_cases.products import ProductContract
from src.use_cases.products.sync_products import PriceChange


def start_text(chat_id: int) -> str:
    return (
        f"Hola. El id de este chat es {chat_id}: agrégalo a TELEGRAM_CHAT_IDS para recibir "
        "los cambios de precio.\n"
        "/tiendas: las tiendas que reviso\n"
        "/buscar <texto>: buscar un producto"
    )


def stores_text(names: Sequence[str]) -> str:
    if not names:
        return "Todavía no reviso ninguna tienda."
    return "Reviso: " + ", ".join(names)


def search_usage_text() -> str:
    return "Uso: /buscar <texto>, por ejemplo /buscar televisor"


def products_text(products: Sequence[ProductContract]) -> str:
    if not products:
        return "No encontré productos con ese nombre."
    return "\n".join(f"{p.store}: {p.name} — S/ {p.price}\n{p.url}" for p in products)


def price_change_text(change: PriceChange) -> str:
    p = change.product
    arrow = "bajó" if p.price < change.old_price else "subió"
    return f"{p.store}: {p.name} {arrow} de S/ {change.old_price} a S/ {p.price}\n{p.url}"
