"""Bootstrap of the worker: the scraping rounds, the Telegram bot and the heartbeat its
healthcheck reads, in one process. Like main.py for the app, it only wires things together."""

import asyncio
import logging
from pathlib import Path
from typing import Protocol

from aiogram import Bot, Dispatcher
from sqlmodel.ext.asyncio.session import AsyncSession

from src.bot import router
from src.bot.messages import price_change_text
from src.config import get_engine, get_settings
from src.notifications import Notifier
from src.notifications.log_notifier_adapter import LogNotifierAdapter
from src.notifications.telegram_notifier_adapter import TelegramNotifierAdapter
from src.scraping import new_http_client, scrape_all
from src.scraping.stores import STORES
from src.use_cases.products import CategoryContract, ProductContract
from src.use_cases.products.dependencies import (
    list_categories_handler,
    search_discounted_products_handler,
    search_products_handler,
    sync_products_handler,
)
from src.use_cases.products.list_categories import ListCategoriesQuery
from src.use_cases.products.search_discounted_products import SearchDiscountedProductsQuery
from src.use_cases.products.search_products import SearchProductsQuery
from src.use_cases.products.sync_products import SyncProductsCommand

logger = logging.getLogger("worker")
HEARTBEAT = Path("/tmp/worker-heartbeat")


class Polling(Protocol):
    """What the worker calls on aiogram's Dispatcher. Its own start_polling has an Unknown in
    its signature, which pyright strict rejects; this protocol is the typed view of it."""

    async def start_polling(self, *bots: Bot) -> None: ...


async def poll(dispatcher: Polling, bot: Bot) -> None:
    await dispatcher.start_polling(bot)


async def heartbeat() -> None:
    while True:
        HEARTBEAT.touch()
        await asyncio.sleep(30)


async def scrape_round(notifier: Notifier) -> None:
    async with new_http_client() as http:
        # Each batch is saved as it comes: the bot sees a department as soon as it is read.
        async for products in scrape_all(STORES, http):
            async with AsyncSession(get_engine(), expire_on_commit=False) as session:
                changes = await sync_products_handler(session).handle(SyncProductsCommand(products))
            for change in changes:
                await notifier.notify(price_change_text(change))


async def scrape_forever(notifier: Notifier, interval_minutes: int) -> None:
    while True:
        # A failed round (the database restarting, say) is logged; the next one runs on time.
        try:
            await scrape_round(notifier)
        except Exception:
            logger.exception("scraping round failed")
        await asyncio.sleep(interval_minutes * 60)


async def search_products(query: SearchProductsQuery) -> list[ProductContract]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await search_products_handler(session).handle(query)


async def search_discounted_products(query: SearchDiscountedProductsQuery) -> list[ProductContract]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await search_discounted_products_handler(session).handle(query)


async def list_categories(query: ListCategoriesQuery) -> list[CategoryContract]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await list_categories_handler(session).handle(query)


async def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    if not STORES:
        logger.warning("no store in src/scraping/stores: the rounds find nothing")
    interval = settings.scrape_interval_minutes
    if not settings.telegram_bot_token:
        logger.warning("TELEGRAM_BOT_TOKEN is empty: no bot, the price changes are only logged")
        await asyncio.gather(heartbeat(), scrape_forever(LogNotifierAdapter(), interval))
        return
    bot = Bot(settings.telegram_bot_token)
    dispatcher = Dispatcher(
        search_products=search_products,
        search_discounted_products=search_discounted_products,
        list_categories=list_categories,
    )
    dispatcher.include_router(router)
    notifier = TelegramNotifierAdapter(bot, settings.telegram_chat_ids)
    await asyncio.gather(heartbeat(), scrape_forever(notifier, interval), poll(dispatcher, bot))


if __name__ == "__main__":
    asyncio.run(main())
