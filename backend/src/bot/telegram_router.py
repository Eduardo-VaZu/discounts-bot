"""The bot's commands. An edge, like a router: it reads the message, calls a use case and
answers with a text from messages.py."""

from collections.abc import Awaitable, Callable

from aiogram import Router
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import LinkPreviewOptions, Message

from src.bot.messages import (
    offers_text,
    offers_usage_text,
    products_text,
    search_usage_text,
    start_text,
    stores_text,
)
from src.scraping.stores import STORES
from src.use_cases.products import ProductContract
from src.use_cases.products.search_discounted_products import SearchDiscountedProductsQuery
from src.use_cases.products.search_products import SearchProductsQuery

# Given by the worker to the dispatcher; aiogram passes it to a handler by its name.
type SearchProducts = Callable[[SearchProductsQuery], Awaitable[list[ProductContract]]]
type SearchDiscountedProducts = Callable[
    [SearchDiscountedProductsQuery], Awaitable[list[ProductContract]]
]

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


@router.message(Command("ofertas"))
async def offers(
    message: Message, command: CommandObject, search_discounted_products: SearchDiscountedProducts
) -> None:
    category = (command.args or "").strip()
    if not category:
        await message.answer(offers_usage_text())
        return
    query = SearchDiscountedProductsQuery(category=category)
    await message.answer(
        offers_text(await search_discounted_products(query)),
        parse_mode=ParseMode.HTML,
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )
