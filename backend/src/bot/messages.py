"""Every text the bot and the notifications send, in one place."""

from collections.abc import Sequence
from decimal import Decimal
from html import escape

from src.use_cases.products import ProductContract, percent_off
from src.use_cases.products.sync_products import PriceChange
from src.use_cases.topics import TopicContract
from src.use_cases.topics.report_topics import TopicReport

# A message holds 4096 characters: 8 blocks with a name cut at 90 stay far under it.
DROPS_SHOWN = 8
NAME_MAX = 90
RECORD_LOW = " · 🔥 mínimo histórico"


def start_text() -> str:
    return (
        "Hola. Te aviso cuando baje el precio de un producto; /stop para dejar de recibirlos.\n"
        "/tiendas: las tiendas que reviso\n"
        "/buscar <texto>: buscar un producto\n"
        "/ofertas <categoría>: los productos en descuento de una categoría\n"
        "/categorias: elige una categoría y mira sus ofertas\n"
        "/excel [categoría]: las ofertas en una hoja de Excel\n"
        "/temas: los temas de un grupo (los administradores los gestionan con /tema)"
    )


def no_offers_saved_text() -> str:
    return "Todavía no hay ofertas guardadas."


def stop_text() -> str:
    return "Listo, ya no recibirás avisos de precio. Con /start los activas de nuevo."


def stores_text(names: Sequence[str]) -> str:
    if not names:
        return "Todavía no reviso ninguna tienda."
    return "Reviso: " + ", ".join(names)


def search_usage_text() -> str:
    return "Uso: /buscar <texto>, por ejemplo /buscar televisor"


def products_text(products: Sequence[ProductContract]) -> str:
    """Telegram HTML, like offers_text: a link in plain text would open a preview per product."""
    if not products:
        return "No encontré productos con ese nombre."
    return "\n\n".join(
        offer_block(p) if percent_off(p.list_price, p.price) >= 1 else plain_block(p)
        for p in products
    )


def topic_usage_text() -> str:
    return (
        "Temas de este grupo (solo administradores):\n"
        "/tema crear 80-99 Tecno: tecnologia, computo\n"
        "/tema editar <hilo> 70-79 Tecno: tecnologia\n"
        "/tema pausar <hilo> · /tema reanudar <hilo>\n"
        "/tema borrar <hilo>\n"
        "/temas: los temas y su <hilo>\n"
        "El primer número es el tramo de descuento; sin categorías, el tema toma todas."
    )


def not_a_forum_text() -> str:
    return "Este chat no tiene Temas activados: actívalos en los ajustes del grupo y reintenta."


def admins_only_text() -> str:
    return "Solo los administradores del grupo pueden gestionar los temas."


def topic_not_found_text() -> str:
    return "No encontré ese tema: mira su número con /temas."


def topic_failed_text(reason: str) -> str:
    return (
        f"Telegram no lo permitió: {reason}\n"
        "El bot debe ser administrador con permiso para gestionar temas "
        "(y para borrar mensajes, si borras un tema)."
    )


def topic_line(topic: TopicContract) -> str:
    words = ", ".join(topic.categories) or "todas las categorías"
    state = "activo" if topic.enabled else "pausado"
    return f"{topic.thread_id} · {topic.name} · {words} · {state}"


def topic_saved_text(topic: TopicContract) -> str:
    return f"Listo:\n{topic_line(topic)}"


def topics_text(topics: Sequence[TopicContract]) -> str:
    if not topics:
        return "Este chat no tiene temas todavía: crea uno con /tema crear 80-99 Tecno: tecnologia"
    return "\n".join(topic_line(t) for t in topics)


def categories_prompt_text() -> str:
    return "Elige una categoría para ver sus ofertas:"


def offers_usage_text() -> str:
    return "Uso: /ofertas <categoría>, por ejemplo /ofertas bebidas"


def offers_text(products: Sequence[ProductContract]) -> str:
    """Telegram HTML: send it with ParseMode.HTML. The name comes from a store, so it is escaped."""
    if not products:
        return "No encontré ofertas en esa categoría."
    return "\n\n".join(offer_block(p) for p in products)


def offer_block(product: ProductContract) -> str:
    """One offer as Telegram HTML: a block of the /ofertas text."""
    percent = percent_off(product.list_price, product.price)
    return block(product, f"<b>-{percent}%</b> ", product.list_price)


def photo_caption(product: ProductContract) -> str:
    """The offer under its photo: no links, the buttons carry them."""
    percent = percent_off(product.list_price, product.price)
    return (
        f"<b>-{percent}%</b> {escape(short_name(product.name))}\n"
        f"S/ {product.price} <s>S/ {product.list_price}</s> · {escape(product.store)}"
        f"{RECORD_LOW if product.record_low else ''}"
    )


def photo_buttons(product: ProductContract) -> list[tuple[str, str]]:
    """(label, url) of the buttons under a photo."""
    buttons = [("Ver producto", product.url)]
    if product.cart_url:
        buttons.append(("🛒 Agregar", product.cart_url))
    return buttons


def plain_block(product: ProductContract) -> str:
    return block(product, "", None)


def block(product: ProductContract, lead: str, before: Decimal | None) -> str:
    link = f'<a href="{escape(product.url)}">{escape(product.store)}</a>'
    prices = f"S/ {product.price}" + (f" <s>S/ {before}</s>" if before else "")
    if product.record_low:
        prices += RECORD_LOW
    cart = f' · <a href="{escape(product.cart_url)}">🛒 Agregar</a>' if product.cart_url else ""
    return f"{lead}{escape(short_name(product.name))}\n{prices} · {link}{cart}"


def short_name(name: str) -> str:
    return name if len(name) <= NAME_MAX else name[: NAME_MAX - 1].rstrip() + "…"


def report_text(report: TopicReport) -> str:
    """The hourly report of a topic as Telegram HTML: how many offers it published, how many of
    them ended, and its best ones as they were published."""
    published = (
        "1 oferta publicada" if report.published == 1 else f"{report.published} ofertas publicadas"
    )
    if report.ended:
        published += " · 1 terminada" if report.ended == 1 else f" · {report.ended} terminadas"
    title = "La mejor" if len(report.best) == 1 else f"Las {len(report.best)} mejores"
    best = "\n\n".join(report.best)
    return f"<b>Resumen de la última hora</b>\n{published}\n\n<b>{title}</b>\n\n{best}"


def ended_text(blocks: Sequence[tuple[str, bool]]) -> str:
    """A published message with the ended offers marked: (block, ended) in their order."""
    return "\n\n".join(f"❌ <b>Oferta terminada</b>\n{b}" if ended else b for b, ended in blocks)


def price_drops_text(changes: Sequence[PriceChange]) -> str | None:
    """One message for all the drops of a batch, the biggest first, or None when none dropped:
    a message per product would flood the chat (Telegram answers 429 past about 1 per second)."""
    drops = sorted(
        # A cent less is noise: it would show as -0%.
        (c for c in changes if percent_off(c.old_price, c.product.price) >= 1),
        key=lambda c: (c.product.price - c.old_price) / c.old_price,
    )
    if not drops:
        return None
    text = "<b>Bajaron de precio</b>\n\n" + "\n\n".join(drop_block(c) for c in drops[:DROPS_SHOWN])
    if len(drops) > DROPS_SHOWN:
        text += f"\n\ny {len(drops) - DROPS_SHOWN} bajadas más: /categorias"
    return text


def drop_block(change: PriceChange) -> str:
    percent = percent_off(change.old_price, change.product.price)
    return block(change.product, f"<b>-{percent}%</b> ", change.old_price)
