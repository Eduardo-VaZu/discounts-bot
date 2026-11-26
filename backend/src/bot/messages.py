"""Every text the bot and the notifications send, in one place."""

from collections.abc import Sequence
from html import escape

from src.use_cases.products import CategoryContract, ProductContract
from src.use_cases.products.sync_products import PriceChange


def start_text(chat_id: int) -> str:
    return (
        f"Hola. El id de este chat es {chat_id}: agrégalo a TELEGRAM_CHAT_IDS para recibir "
        "los cambios de precio.\n"
        "/tiendas: las tiendas que reviso\n"
        "/buscar <texto>: buscar un producto\n"
        "/ofertas <categoría>: los productos en descuento de una categoría\n"
        "/categorias: las categorías que tienen ofertas"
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


def categories_text(categories: Sequence[CategoryContract]) -> str:
    if not categories:
        return "Todavía no hay ofertas guardadas."
    lines = [f"{c.name} ({c.offers})" for c in categories]
    return (
        "Categorías con ofertas:\n"
        + "\n".join(lines)
        + "\n\nUsa /ofertas <categoría>, por ejemplo /ofertas bebidas"
    )


def offers_usage_text() -> str:
    return "Uso: /ofertas <categoría>, por ejemplo /ofertas bebidas"


def offers_text(products: Sequence[ProductContract]) -> str:
    """Telegram HTML: send it with ParseMode.HTML. The name comes from a store, so it is escaped."""
    if not products:
        return "No encontré ofertas en esa categoría."
    return "\n\n".join(offer_caption(p) for p in products)


def offer_caption(product: ProductContract) -> str:
    """One offer as Telegram HTML: the text of /ofertas and the caption of its photo."""
    percent_off = round((product.list_price - product.price) / product.list_price * 100)
    link = f'<a href="{escape(product.url)}">{escape(product.store)}</a>'
    prices = f"S/ {product.price} <s>S/ {product.list_price}</s>"
    return f"<b>-{percent_off}%</b> {escape(product.name)}\n{prices} · {link}"


def price_change_text(change: PriceChange) -> str:
    p = change.product
    arrow = "bajó" if p.price < change.old_price else "subió"
    return f"{p.store}: {p.name} {arrow} de S/ {change.old_price} a S/ {p.price}\n{p.url}"
