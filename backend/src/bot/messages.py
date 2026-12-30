"""Every text the bot and the notifications send, in one place."""

from collections.abc import Sequence
from decimal import Decimal
from html import escape
from itertools import groupby
from operator import itemgetter

from src.use_cases.products import ProductContract, percent_off
from src.use_cases.topics import TopicContract
from src.use_cases.topics.report_topics import TopicReport

# One offer message holds a name cut at 90 characters, far under Telegram's 4096.
NAME_MAX = 90
RECORD_LOW = " · 🔥 mínimo histórico"
# For the digests, below. A store that is not here shows its own name in capitals.
STORE_TITLES = {
    "plazavea": "🟡 <b>Plaza Vea</b>",
    "oechsle": "🔴 <b>Oechsle</b>",
    "promart": "🟠 <b>Promart</b>",
    "tottus": "🟢 <b>Tottus</b>",
    "realplaza": "🟣 <b>Real Plaza</b>",
}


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
        "/tema base: crea los temas por rubro, o los pone al día\n"
        "/tema crear 80-99 Tecno: tecnologia, computo\n"
        "/tema editar <hilo> 70-79 Tecno: tecnologia\n"
        "/tema pausar <hilo> · /tema reanudar <hilo>\n"
        "/tema borrar <hilo>\n"
        "/temas: los temas y su <hilo>\n"
        "El primer número es el tramo de descuento; sin categorías, el tema toma todas."
    )


def base_topics_text(created: int, existing: int, updated: int = 0) -> str:
    if not created:
        done = "Los temas base ya estaban en este grupo"
    else:
        done = "1 tema base creado" if created == 1 else f"{created} temas base creados"
        done += f"; {existing} ya existían" if existing else ""
    if updated:
        done += "; 1 actualizado" if updated == 1 else f"; {updated} actualizados"
    return done + "."


def not_a_forum_text() -> str:
    return "Este chat no tiene Temas activados: actívalos en los ajustes del grupo y reintenta."


def admins_only_text() -> str:
    return "Solo los administradores del grupo pueden gestionar los temas."


def topic_gone_text() -> str:
    return "Ese tema ya no existía en Telegram: lo quité de la lista."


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
    return " · ".join([str(topic.thread_id), topic.name, words, *price_range(topic), state])


def price_range(topic: TopicContract) -> list[str]:
    """Nothing when the topic takes any price."""
    parts: list[str] = []
    if topic.above_price:
        parts.append(f"más de S/ {topic.above_price.normalize():f}")
    if topic.max_price is not None:
        parts.append(f"hasta S/ {topic.max_price.normalize():f}")
    return [" y ".join(parts)] if parts else []


def topic_saved_text(topic: TopicContract) -> str:
    return f"Listo:\n{topic_line(topic)}"


# What one Telegram message holds.
TELEGRAM_TEXT_LIMIT = 4096


def split_text(text: str, limit: int = TELEGRAM_TEXT_LIMIT) -> list[str]:
    """The text in messages of at most `limit` characters, cut between lines; one line longer
    than the limit is cut where it must be."""
    parts: list[str] = []
    current = ""
    for line in text.split("\n"):
        for start in range(0, max(len(line), 1), limit):
            piece = line[start : start + limit]
            if current and len(current) + 1 + len(piece) > limit:
                parts.append(current)
                current = piece
            else:
                current = f"{current}\n{piece}" if current else piece
    parts.append(current)
    return parts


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


def excel_busy_text() -> str:
    return "Ya estoy armando un Excel para este chat: espera a que llegue."


def excel_cut_text(limit: int) -> str:
    return (
        f"Hay más ofertas que las {limit:,} del archivo, que trae las de mayor descuento. "
        "Pide una categoría con /excel <categoría> para ver el resto."
    )


def excel_prompt_text(category: str) -> str:
    return f"Todas las ofertas de {category} en una hoja de Excel:"


def more_drops_text(count: int) -> str:
    return f"y {count} bajadas más: /categorias"


def offer_text(product: ProductContract, before: Decimal | None = None) -> str:
    """One offer as Telegram HTML, a block like the reference group's: the store on top, then the
    price, the discount and the name as a link to the product, with the cart icon as a link when
    there is one. `before` is the price shown struck, the regular one unless told. Under 1% off it
    shows no discount."""
    was = product.list_price if before is None else before
    percent = percent_off(was, product.price)
    price = f"S/ {product.price}"
    if percent >= 1:
        price += f" <s>S/ {was}</s> ▼{percent}%"
    name = f'<a href="{escape(product.url)}">{escape(short_name(product.name))}</a>'
    cart = f' <a href="{escape(product.cart_url)}">🛒</a>' if product.cart_url else ""
    tag = RECORD_LOW if product.record_low else ""
    return f"🛍 <b>{escape(product.store.upper())}</b>\n{price} {name}{cart}{tag}"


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


def ended_line(line: str) -> str:
    return f"❌ <s>{line}</s>"


def digest_text(title: str, lines: Sequence[tuple[str, str]]) -> str:
    """A digest as Telegram HTML: its title, then the offers, (store, line), under the name of
    each store. The bot no longer sends digests (2026-12-29 and 30): this writes again the ones
    still in the topics when an offer of them ends."""
    stores = [
        f"{STORE_TITLES.get(store, f'🛍 <b>{escape(store.upper())}</b>')}\n"
        + "\n".join(line for _, line in offers)
        for store, offers in groupby(lines, key=itemgetter(0))
    ]
    return "\n\n".join([title, *stores])


def ended_text(blocks: Sequence[tuple[str, bool]]) -> str:
    """A published message with the ended offers marked: (block, ended) in their order."""
    return "\n\n".join(f"❌ <b>Oferta terminada</b>\n{b}" if ended else b for b, ended in blocks)
