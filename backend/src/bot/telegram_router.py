"""The bot's commands. An edge, like a router: it reads the message, calls a use case and
answers with a text from messages.py."""

import logging
from collections.abc import Awaitable, Callable, Sequence

from aiogram import Router
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import LinkPreviewOptions, Message

from src.bot.messages import (
    categories_text,
    offer_caption,
    offers_text,
    offers_usage_text,
    products_text,
    search_usage_text,
    start_text,
    stores_text,
)
from src.scraping.stores import STORES
from src.use_cases.products import CategoryContract, ProductContract
from src.use_cases.products.list_categories import ListCategoriesQuery
from src.use_cases.products.search_discounted_products import SearchDiscountedProductsQuery
from src.use_cases.products.search_products import SearchProductsQuery

# Given by the worker to the dispatcher; aiogram passes it to a handler by its name.
type SearchProducts = Callable[[SearchProductsQuery], Awaitable[list[ProductContract]]]
type SearchDiscountedProducts = Callable[
    [SearchDiscountedProductsQuery], Awaitable[list[ProductContract]]
]

type ListCategories = Callable[[ListCategoriesQuery], Awaitable[list[CategoryContract]]]

logger = logging.getLogger(__name__)
router = Router()


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(start_text(message.chat.id))


@router.message(Command("tiendas"))
async def stores(message: Message) -> None:
    await message.answer(stores_text([s.name for s in STORES]))


@router.message(Command("buscar"))
async def search(message: Message, command: CommandObject, search_products: SearchProducts) -> None:
    text = (command.args or "").strip()
    if not text:
        await message.answer(search_usage_text())
        return
    await message.answer(products_text(await search_products(SearchProductsQuery(text=text))))


@router.message(Command("categorias"))
async def categories(message: Message, list_categories: ListCategories) -> None:
    await message.answer(categories_text(await list_categories(ListCategoriesQuery())))


@router.message(Command("ofertas"))
async def offers(
    message: Message, command: CommandObject, search_discounted_products: SearchDiscountedProducts
) -> None:
    category = (command.args or "").strip()
    if not category:
        await message.answer(offers_usage_text())
        return
    query = SearchDiscountedProductsQuery(category=category)
    await send_offers(message, await search_discounted_products(query))


async def send_offers(message: Message, products: Sequence[ProductContract]) -> None:
    """One photo per offer, with its own caption: Telegram shows the caption of an album only
    when a single photo has one. An offer with no photo, or whose photo Telegram cannot fetch,
    goes in a text message at the end."""
    as_text: list[ProductContract] = []
    for product in products:
        if not product.image_url:
            as_text.append(product)
            continue
        try:
            await message.answer_photo(
                product.image_url, caption=offer_caption(product), parse_mode=ParseMode.HTML
            )
        except TelegramBadRequest:
            logger.warning("Telegram rejected the image of %s", product.url, exc_info=True)
            as_text.append(product)
    if as_text or not products:
        await message.answer(
            offers_text(as_text),
            parse_mode=ParseMode.HTML,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )
