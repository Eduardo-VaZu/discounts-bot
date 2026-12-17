"""The bot's commands. An edge, like a router: it reads the message, calls a use case and
answers with a text from messages.py."""

import asyncio
import re
from collections.abc import Awaitable, Callable

from aiogram import Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from src.bot.allowed_chat import allowed_chat
from src.bot.category_callbacks import ShowExcel, ShowOffers
from src.bot.keyboards import categories_keyboard, excel_keyboard
from src.bot.messages import (
    categories_prompt_text,
    excel_busy_text,
    excel_cut_text,
    excel_prompt_text,
    no_offers_in_category_text,
    no_offers_saved_text,
    no_products_found_text,
    offers_usage_text,
    search_usage_text,
    start_text,
    stop_text,
    stores_text,
)
from src.bot.offer_delivery import send_offer
from src.bot.offers_workbook import offers_workbook
from src.notifications import Notifier
from src.scraping.stores import STORES
from src.use_cases.products import CategoryContract, ProductContract
from src.use_cases.products.list_categories import ListCategoriesQuery
from src.use_cases.products.search_discounted_products import SearchDiscountedProductsQuery
from src.use_cases.products.search_products import SearchProductsQuery
from src.use_cases.subscribers.subscribe_chat import SubscribeChatCommand
from src.use_cases.subscribers.unsubscribe_chat import UnsubscribeChatCommand

# Given by the worker to the dispatcher; aiogram passes it to a handler by its name.
type SearchProducts = Callable[[SearchProductsQuery], Awaitable[list[ProductContract]]]
type SearchDiscountedProducts = Callable[
    [SearchDiscountedProductsQuery], Awaitable[list[ProductContract]]
]

type ListCategories = Callable[[ListCategoriesQuery], Awaitable[list[CategoryContract]]]
type SubscribeChat = Callable[[SubscribeChatCommand], Awaitable[None]]
type UnsubscribeChat = Callable[[UnsubscribeChatCommand], Awaitable[None]]

# The most offers one sheet holds: far above any store's catalog and under Excel's own row limit.
# A longer list is cut and the caption says so.
EXCEL_MAX_OFFERS = 100_000
# Chats with an export being built: one at a time each, since a sheet takes seconds and memory.
exporting: set[int] = set()

router = Router()
router.message.filter(allowed_chat)
router.callback_query.filter(allowed_chat)


@router.message(CommandStart())
async def start(message: Message, subscribe_chat: SubscribeChat) -> None:
    await subscribe_chat(SubscribeChatCommand(chat_id=message.chat.id))
    await message.answer(start_text())


@router.message(Command("stop"))
async def stop(message: Message, unsubscribe_chat: UnsubscribeChat) -> None:
    await unsubscribe_chat(UnsubscribeChatCommand(chat_id=message.chat.id))
    await message.answer(stop_text())


@router.message(Command("tiendas"))
async def stores(message: Message) -> None:
    await message.answer(stores_text([s.name for s in STORES]))


@router.message(Command("buscar"))
async def search(
    message: Message, command: CommandObject, search_products: SearchProducts, notifier: Notifier
) -> None:
    text = (command.args or "").strip()
    if not text:
        await message.answer(search_usage_text())
        return
    found = await search_products(SearchProductsQuery(text=text))
    if not found:
        await message.answer(no_products_found_text())
        return
    await reply_with_offers(notifier, message, found)


@router.message(Command("categorias"))
async def categories(message: Message, list_categories: ListCategories) -> None:
    found = await list_categories(ListCategoriesQuery())
    if not found:
        await message.answer(no_offers_saved_text())
        return
    await message.answer(categories_prompt_text(), reply_markup=categories_keyboard(found))


@router.callback_query(ShowOffers.filter())
async def show_offers(
    callback: CallbackQuery,
    callback_data: ShowOffers,
    search_discounted_products: SearchDiscountedProducts,
    notifier: Notifier,
) -> None:
    await callback.answer()  # stops the spinner on the button
    if isinstance(callback.message, Message):
        await send_offers(
            callback.message,
            callback_data.name,
            search_discounted_products,
            notifier,
            callback_data.department,
        )


@router.callback_query(ShowExcel.filter())
async def show_excel(
    callback: CallbackQuery,
    callback_data: ShowExcel,
    search_discounted_products: SearchDiscountedProducts,
) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await send_excel(
            callback.message,
            callback_data.name,
            search_discounted_products,
            callback_data.department,
        )


@router.message(Command("ofertas"))
async def offers(
    message: Message,
    command: CommandObject,
    search_discounted_products: SearchDiscountedProducts,
    notifier: Notifier,
) -> None:
    category = (command.args or "").strip()
    if not category:
        await message.answer(offers_usage_text())
        return
    await send_offers(message, category, search_discounted_products, notifier)


@router.message(Command("excel"))
async def excel(
    message: Message, command: CommandObject, search_discounted_products: SearchDiscountedProducts
) -> None:
    await send_excel(message, (command.args or "").strip(), search_discounted_products)


async def send_offers(
    message: Message,
    category: str,
    search_discounted_products: SearchDiscountedProducts,
    notifier: Notifier,
    department: bool = False,
) -> None:
    products = await search_discounted_products(
        SearchDiscountedProductsQuery(category=category, department=department)
    )
    if not products:
        await message.answer(no_offers_in_category_text())
        return
    await reply_with_offers(notifier, message, products)
    # The Excel is the way to the rest: it comes after the last offer, where the eyes end.
    await message.answer(
        excel_prompt_text(category), reply_markup=excel_keyboard(category, department)
    )


async def reply_with_offers(
    notifier: Notifier, message: Message, products: list[ProductContract]
) -> None:
    """Each product as its own message, in the topic the command was written in, if any."""
    thread_id = message.message_thread_id if message.is_topic_message else None
    for product in products:
        await send_offer(notifier, message.chat.id, thread_id, product)


async def send_excel(
    message: Message,
    category: str,
    search_discounted_products: SearchDiscountedProducts,
    department: bool = False,
) -> None:
    """The offers of a category, or of every category when it is empty, as a workbook."""
    chat_id = message.chat.id
    if chat_id in exporting:
        await message.answer(excel_busy_text())
        return
    exporting.add(chat_id)
    try:
        # One more than the sheet holds, to know whether the list was cut.
        query = SearchDiscountedProductsQuery(
            category=category, limit=EXCEL_MAX_OFFERS + 1, department=department
        )
        products = await search_discounted_products(query)
        if not products:
            await message.answer(no_offers_saved_text())
            return
        cut = len(products) > EXCEL_MAX_OFFERS
        # Building a big sheet takes seconds: off the event loop, so the bot keeps answering.
        data = await asyncio.to_thread(offers_workbook, products[:EXCEL_MAX_OFFERS])
        slug = re.sub(r"\W+", "-", category.lower()).strip("-")
        name = "-".join(filter(None, ["ofertas", slug]))
        document = BufferedInputFile(data, filename=f"{name}.xlsx")
        if cut:
            await message.answer_document(document, caption=excel_cut_text(EXCEL_MAX_OFFERS))
        else:
            await message.answer_document(document)
    finally:
        exporting.discard(chat_id)
