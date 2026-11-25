"""The bot's commands. An edge, like a router: it reads the message, calls a use case and
answers with a text from messages.py."""

from collections.abc import Awaitable, Callable

from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import Message

from src.bot.messages import products_text, search_usage_text, start_text, stores_text
from src.scraping.stores import STORES
from src.use_cases.products import ProductContract
from src.use_cases.products.search_products import SearchProductsQuery

# Given by the worker to the dispatcher; aiogram passes it to a handler by its name.
type SearchProducts = Callable[[SearchProductsQuery], Awaitable[list[ProductContract]]]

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
