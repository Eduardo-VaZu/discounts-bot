"""Every text the bot and the notifications send, in one place."""

from collections.abc import Sequence
from decimal import Decimal
from html import escape

from src.use_cases.products import ProductContract, percent_off
from src.use_cases.topics import TopicContract
from src.use_cases.topics.report_topics import TopicReport

# One offer message holds a name cut at 90 characters, far under Telegram's 4096 and the 1024 of a
# photo caption.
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


def no_products_found_text() -> str:
    return "No encontré productos con ese nombre."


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


def no_offers_in_category_text() -> str:
    return "No encontré ofertas en esa categoría."


def excel_prompt_text(category: str) -> str:
    return f"Todas las ofertas de {category} en una hoja de Excel:"


def more_drops_text(count: int) -> str:
    return f"y {count} bajadas más: /categorias"


def offer_text(product: ProductContract, before: Decimal | None = None) -> str:
    """One offer as Telegram HTML with its links, the message of a product with no photo. `before`
    is the price shown struck, the regular one unless told. Under 1% off it shows no discount."""
    lead, prices = pricing(product, before)
    tag = RECORD_LOW if product.record_low else ""
    link = f'<a href="{escape(product.url)}">{escape(product.store)}</a>'
    cart = f' · <a href="{escape(product.cart_url)}">🛒 Agregar</a>' if product.cart_url else ""
    return f"{lead}{escape(short_name(product.name))}\n{prices}{tag} · {link}{cart}"


def photo_caption(product: ProductContract, before: Decimal | None = None) -> str:
    """The offer under its photo: no links, the buttons carry them."""
    lead, prices = pricing(product, before)
    tag = RECORD_LOW if product.record_low else ""
    return f"{lead}{escape(short_name(product.name))}\n{prices} · {escape(product.store)}{tag}"


def pricing(product: ProductContract, before: Decimal | None) -> tuple[str, str]:
    """The percentage and the price line every offer message shares."""
    was = product.list_price if before is None else before
    percent = percent_off(was, product.price)
    lead = f"<b>-{percent}%</b> " if percent >= 1 else ""
    prices = f"S/ {product.price}" + (f" <s>S/ {was}</s>" if percent >= 1 else "")
    return lead, prices


def photo_buttons(product: ProductContract) -> list[tuple[str, str]]:
    """(label, url) of the buttons under a photo."""
    buttons = [("Ver producto", product.url)]
    if product.cart_url:
        buttons.append(("🛒 Agregar", product.cart_url))
    return buttons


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
