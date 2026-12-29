"""Bootstrap of the worker: the scraping rounds, the Telegram bot and the heartbeat its
healthcheck reads, in one process. Like main.py for the app, it only wires things together."""

import asyncio
import logging
import math
import shutil
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from datetime import time as day_time
from itertools import batched
from pathlib import Path
from typing import Protocol

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramAPIError
from sqlmodel.ext.asyncio.session import AsyncSession

from src.bot import router
from src.bot.commands import COMMANDS
from src.bot.messages import (
    digest_line,
    digest_text,
    digest_title,
    ended_line,
    ended_text,
    more_drops_text,
)
from src.bot.offer_delivery import biggest_drops, send_offer
from src.bot.topic_router import router as topic_router
from src.config import get_engine, get_settings
from src.healthcheck import HEARTBEAT, ROUND_MARKS
from src.notifications import Notifier
from src.notifications.log_notifier_adapter import LogNotifierAdapter
from src.notifications.telegram_notifier_adapter import TelegramNotifierAdapter
from src.scraping import StoreScraper, new_http_client, scrape_all, scrape_products_all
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
from src.use_cases.products.sync_products import (
    PriceChange,
    ScrapedProduct,
    SyncProductsCommand,
    SyncResult,
)
from src.use_cases.subscribers.dependencies import (
    list_subscribers_handler,
    subscribe_chat_handler,
    unsubscribe_chat_handler,
)
from src.use_cases.subscribers.list_subscribers import ListSubscribersQuery
from src.use_cases.subscribers.subscribe_chat import SubscribeChatCommand
from src.use_cases.subscribers.unsubscribe_chat import UnsubscribeChatCommand
from src.use_cases.topics import TopicContract
from src.use_cases.topics.backfill_topic import BackfillTopicCommand
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.delete_topic import DeleteTopicCommand
from src.use_cases.topics.dependencies import (
    backfill_topic_handler,
    create_topic_handler,
    delete_topic_handler,
    end_offers_handler,
    list_open_offers_handler,
    list_topics_handler,
    mark_offers_ended_handler,
    mark_offers_published_handler,
    record_misses_handler,
    select_topic_offers_handler,
    update_topic_handler,
)
from src.use_cases.topics.end_offers import EndOffersCommand
from src.use_cases.topics.list_open_offers import ListOpenOffersQuery
from src.use_cases.topics.list_topics import ListTopicsQuery
from src.use_cases.topics.mark_offers_ended import MarkOffersEndedCommand
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.record_misses import RecordMissesCommand
from src.use_cases.topics.select_topic_offers import SelectTopicOffersCommand, TopicOffers
from src.use_cases.topics.update_topic import UpdateTopicCommand

logger = logging.getLogger("worker")
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
# Peru has no daylight saving time, so a fixed offset is right all year.
LIMA = timezone(timedelta(hours=-5))
# The topics publish in these hours, by the clock of Lima; what is found at night and is still on
# goes in the first digest. The minute after 23:00 lets that last digest out.
OPENS, CLOSES = day_time(8, 0), day_time(23, 1)
# Telegram formats at most 100 pieces (links, bold, struck) of a message, and an offer has up to 4.
DIGEST_OFFERS = 20
# The drops of a batch each chat is told one by one; the rest are only counted, so one scraping
# batch never fills a chat with offers.
DROPS_SHOWN = 8
# The most drops a chat is told in a window of time, over all the batches of all the stores: after
# a pause of hours (a laptop asleep) hundreds of prices have moved, and a chat would get a message
# for each. The rest are counted in one line at the end of a store's round.
DROPS_PER_HOUR = 40
DROPS_WINDOW_SECONDS = 3600.0
# A topic that refuses this many offers in a row (a deleted thread, a bot without permission) gets
# no more of its batch. Not the first refusal: one offer with a text Telegram rejects would block
# its whole topic, since it is always first by discount.
REFUSALS_BEFORE_SKIP = 3
# Whoever selects offers and sends them holds it until they are recorded: the round and a /tema
# command read the same records and the hour's count, and without it both send the same offer.
# One for every topic: all of them go to one chat whose sends are paced anyway.
PUBLISHING = asyncio.Lock()
# The loops of the stores end offers at the same time; one sweep at a time keeps two of them from
# editing the same message.
ENDING = asyncio.Lock()
# The least a store rests, as a share of the interval, so a round as long as the interval does not
# turn into one request storm without pause.
MIN_REST_SHARE = 0.1


class Polling(Protocol):
    """What the worker calls on aiogram's Dispatcher. Its own start_polling has an Unknown in
    its signature, which pyright strict rejects; this protocol is the typed view of it."""

    async def start_polling(self, *bots: Bot) -> None: ...


async def poll(dispatcher: Polling, bot: Bot) -> None:
    await dispatcher.start_polling(bot)


def configure_logging(level: str) -> None:
    logging.basicConfig(level=level.upper(), format=LOG_FORMAT)
    # One INFO line per request would fill the log of a round that makes thousands.
    logging.getLogger("httpx").setLevel(logging.WARNING)


@dataclass
class DropBudget:
    """The drops that may still be told to each chat in the current window, shared by the loops
    of every store, and how many were left untold. The limit is back when a window ends."""

    limit: int
    window_seconds: float = math.inf
    clock: Callable[[], float] = time.monotonic
    left: int = field(init=False)
    untold: int = 0
    _opened: float = field(init=False)

    def __post_init__(self) -> None:
        self.left = self.limit
        self._opened = self.clock()

    def take(self, drops: int, at_most: int) -> int:
        """How many of `drops` may be told now, no more than `at_most`; the rest are counted."""
        now = self.clock()
        if now - self._opened >= self.window_seconds:
            self.left = self.limit
            self._opened = now
        shown = min(drops, at_most, self.left)
        self.left -= shown
        self.untold += drops - shown
        return shown

    def take_untold(self) -> int:
        """The drops left untold since the last call, each counted once."""
        untold, self.untold = self.untold, 0
        return untold


@dataclass
class OfferPool:
    """The offers the rounds just read, for the digests to choose among every store at once and
    not in the order the stores are read. In memory: the database does not know when a product
    that did not change was last read, and the first round after a restart fills it again."""

    keep_seconds: float
    # The time of day and not a monotonic clock, which stands still while a laptop sleeps.
    clock: Callable[[], float] = time.time
    _read: dict[tuple[str, str], tuple[float, ScrapedProduct]] = field(
        default_factory=dict[tuple[str, str], tuple[float, ScrapedProduct]]
    )
    _lows: set[tuple[str, str]] = field(default_factory=set[tuple[str, str]])

    def add(self, products: Sequence[ScrapedProduct], changes: Sequence[PriceChange]) -> None:
        now = self.clock()
        for product in products:
            key = (product.store, product.sku)
            if product.list_price > product.price:
                self._read[key] = (now, product)
            else:
                self._read.pop(key, None)
        for change in changes:
            key = (change.product.store, change.sku)
            if change.record_low:
                self._lows.add(key)
            else:
                self._lows.discard(key)

    def offers(self) -> list[ScrapedProduct]:
        """The offers read in the last `keep_seconds`; the older ones are forgotten."""
        since = self.clock() - self.keep_seconds
        self._read = {key: found for key, found in self._read.items() if found[0] >= since}
        self._lows &= self._read.keys()
        return [product for _, product in self._read.values()]

    def record_lows(self) -> frozenset[tuple[str, str]]:
        return frozenset(self._lows)


@dataclass
class PublishBatch:
    """A saved batch waiting for its messages. `store` holds the counters of its store in the
    round and `failed` the batches of that round that failed: both are the round's, shared."""

    products: list[ScrapedProduct]
    synced: SyncResult
    store: Counter[str]
    failed: list[int]


@dataclass
class FinishRound:
    """What a round has left to say once its batches went out, in the order of the queue."""

    stores: Sequence[StoreScraper]
    started: float
    totals: dict[str, Counter[str]]
    failed: list[int]


async def heartbeat() -> None:
    while True:
        HEARTBEAT.touch()
        await asyncio.sleep(30)


async def publish_topic_offers(
    notifier: Notifier, allowed: Sequence[int], offers: TopicOffers
) -> tuple[int, int]:
    """Sends each offer to its topic as its own message and records each one as soon as Telegram
    delivers it, so a restart in the middle of the batch loses no sent offer and the next round
    does not send it again. A refused send leaves the offer unrecorded, so the next digest may
    take it; after REFUSALS_BEFORE_SKIP in a row the rest of the batch is left out. A chat off the
    allowed list gets nothing and nothing is recorded. Gives how many were sent and refused."""
    if allowed and offers.chat_id not in allowed:
        return 0, 0
    refused = 0
    delivered_count = 0
    refused_total = 0
    for done, (product, price) in enumerate(
        zip(offers.products, offers.prices, strict=True), start=1
    ):
        sent = await send_offer(notifier, offers.chat_id, offers.thread_id, product)
        if sent is None:
            refused += 1
            refused_total += 1
            if refused == REFUSALS_BEFORE_SKIP:
                logger.warning(
                    "topic %s of chat %s refused %s offers in a row, %s left out of this batch",
                    offers.thread_id,
                    offers.chat_id,
                    refused,
                    len(offers.products) - done,
                )
                return delivered_count, refused_total
            continue
        refused = 0
        delivered_count += 1
        message_id, block = sent
        delivered = price.model_copy(update={"message_id": message_id, "block": block})
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            await mark_offers_published_handler(session).handle(
                MarkOffersPublishedCommand(topic_id=offers.topic_id, prices=[delivered])
            )
    return delivered_count, refused_total


def lima_now() -> datetime:
    return datetime.now(LIMA)


def is_open(now: datetime) -> bool:
    return OPENS <= now.time() < CLOSES


def seconds_to_next_hour(now: datetime) -> float:
    """One second past the hour, so a timer that fires a little early does not publish twice."""
    return 3601 - (now.minute * 60 + now.second + now.microsecond / 1_000_000)


async def publish_digest(
    notifier: Notifier, allowed: Sequence[int], offers: TopicOffers, at: datetime
) -> int:
    """Sends the offers of a topic in one message, grouped by store, and records them once Telegram
    delivers it. A refused digest records nothing, so the next one selects its offers again.
    Gives how many offers were delivered."""
    if allowed and offers.chat_id not in allowed:
        return 0
    delivered_count = 0
    deals = zip(offers.products, offers.prices, strict=True)
    for deal in batched(deals, DIGEST_OFFERS, strict=False):
        # They come by discount: the store of the best offer goes first.
        stores = list(dict.fromkeys(product.store for product, _ in deal))
        grouped = sorted(deal, key=lambda d: stores.index(d[0].store))
        heading = digest_title(offers.topic_name, at, len(grouped))
        lines = [(product.store, digest_line(product)) for product, _ in grouped]
        message_id = await notifier.notify_topic(
            offers.chat_id, offers.thread_id, digest_text(heading, lines)
        )
        if message_id is None:
            break
        delivered_count += len(grouped)
        delivered = [
            price.model_copy(
                update={
                    "message_id": message_id,
                    "position": position,
                    "block": line,
                    "heading": heading,
                }
            )
            for position, ((_, price), (_, line)) in enumerate(zip(grouped, lines, strict=True))
        ]
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            await mark_offers_published_handler(session).handle(
                MarkOffersPublishedCommand(topic_id=offers.topic_id, prices=delivered)
            )
    return delivered_count


async def publish_digests(
    notifier: Notifier, allowed: Sequence[int], pool: OfferPool, at: datetime
) -> None:
    """The digest of every topic, out of what all the stores show now."""
    async with PUBLISHING:
        products = pool.offers()
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            selected = await select_topic_offers_handler(session).handle(
                SelectTopicOffersCommand(products, record_lows=pool.record_lows())
            )
        delivered = 0
        for offers in selected:
            delivered += await publish_digest(notifier, allowed, offers, at)
    logger.info(
        "digest: %d of %d offers delivered, %d topics, out of %d read",
        delivered,
        sum(len(offers.products) for offers in selected),
        len(selected),
        len(products),
    )


async def digest_forever(notifier: Notifier, allowed: Sequence[int], pool: OfferPool) -> None:
    while True:
        await asyncio.sleep(seconds_to_next_hour(lima_now()))
        now = lima_now()
        if not is_open(now):
            continue
        # Like a scraping round: a failed digest is logged and the next hour tries again.
        try:
            await publish_digests(notifier, allowed, pool, now)
        except Exception:
            logger.exception("hourly digest failed")


async def tell_drops(
    notifier: Notifier, changes: Sequence[PriceChange], budget: DropBudget
) -> None:
    """Tells every subscriber the biggest price drops of a batch, each as its own message like
    any offer, while the window's budget lasts. A chat that cannot be reached gets one try, not
    the rest of the batch."""
    drops = biggest_drops(changes)
    shown = drops[: budget.take(len(drops), at_most=DROPS_SHOWN)]
    if not shown:
        return
    for chat_id in await notifier.subscribers():
        for change in shown:
            if await send_offer(notifier, chat_id, None, change.product, change.old_price) is None:
                break


async def tell_untold_drops(notifier: Notifier, budget: DropBudget) -> None:
    """One line to each subscriber with the drops nobody was told since the last line."""
    untold = budget.take_untold()
    if not untold:
        return
    for chat_id in await notifier.subscribers():
        await notifier.notify_topic(chat_id, None, more_drops_text(untold))


async def end_offers(notifier: Notifier, allowed: Sequence[int], command: EndOffersCommand) -> None:
    """Edits the published messages whose offer ended. An offer is flagged ended only once its
    edit worked: a refused one is found again by the next sweep."""
    async with ENDING:
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            ended = await end_offers_handler(session).handle(command)
        for message in ended:
            if allowed and message.chat_id not in allowed:
                continue
            if message.heading is None:
                text = ended_text([(b.text, b.ended) for b in message.blocks])
            else:
                lines = [
                    (b.store, ended_line(b.text) if b.ended else b.text) for b in message.blocks
                ]
                text = digest_text(message.heading, lines)
            if not await notifier.edit_topic_message(message.chat_id, message.message_id, text):
                continue
            async with AsyncSession(get_engine(), expire_on_commit=False) as session:
                await mark_offers_ended_handler(session).handle(
                    MarkOffersEndedCommand(ids=message.offer_ids)
                )


async def save_batch(products: Sequence[ScrapedProduct]) -> SyncResult:
    """What a round does with each batch it reads, a walked one or a re-read one: it is saved, and
    the price changes and the new products are what its messages are made of."""
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await sync_products_handler(session).handle(SyncProductsCommand(products))


async def publish_batch(
    notifier: Notifier,
    allowed: Sequence[int],
    products: Sequence[ScrapedProduct],
    synced: SyncResult,
    drops: DropBudget,
) -> tuple[int, int]:
    """The messages of a saved batch: its price drops and its exceptional offers go out, and a
    price that went back up ends offers. The other offers wait for the digest of the hour. Gives
    how many offers were sent and refused."""
    # It goes before the topics: the price change is saved and never detected again.
    await tell_drops(notifier, synced.changes, drops)
    sent = refused = 0
    if is_open(lima_now()):
        sent, refused = await publish_exceptional(notifier, allowed, products, synced)
    # A price that went back up ends the offers published at the lower one.
    rises = [(c.product.store, c.sku) for c in synced.changes if c.product.price > c.old_price]
    if rises:
        await end_offers(notifier, allowed, EndOffersCommand(keys=rises))
    return sent, refused


async def publish_exceptional(
    notifier: Notifier,
    allowed: Sequence[int],
    products: Sequence[ScrapedProduct],
    synced: SyncResult,
) -> tuple[int, int]:
    """The offers that cannot wait for a digest, each as its own message. Only the ones that just
    appeared: an old clearance would use up the hour's places of a price error."""
    offered = synced.just_offered()
    products = [p for p in products if (p.store, p.sku) in offered]
    if not products:
        return 0, 0
    async with PUBLISHING:
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            topic_offers = await select_topic_offers_handler(session).handle(
                SelectTopicOffersCommand(
                    products,
                    record_lows=frozenset(
                        (c.product.store, c.sku) for c in synced.changes if c.record_low
                    ),
                    alone=True,
                )
            )
        sent = refused = 0
        for batch in topic_offers:
            batch_sent, batch_refused = await publish_topic_offers(notifier, allowed, batch)
            sent += batch_sent
            refused += batch_refused
    return sent, refused


class Publisher:
    """Sends what the rounds saved, one batch at a time and at the pace of Telegram, while the
    loops of the stores go on reading: a round ends when its batches are saved, not when its
    messages are delivered. The offers are chosen when their batch's turn comes, so a batch of an
    earlier round never makes a later one repeat an offer. What is queued is lost in a restart;
    the next round reads those products again and the digest takes the undelivered offers."""

    def __init__(
        self, notifier: Notifier, allowed: Sequence[int], drops: DropBudget, pool: OfferPool
    ) -> None:
        self._pool = pool
        self._notifier = notifier
        self._allowed = allowed
        self._drops = drops
        self._jobs: asyncio.Queue[PublishBatch | FinishRound] = asyncio.Queue()

    def submit(self, job: PublishBatch | FinishRound) -> None:
        if isinstance(job, PublishBatch):  # at once: a digest does not wait for the queue
            self._pool.add(job.products, job.synced.changes)
        self._jobs.put_nowait(job)

    async def drain(self) -> None:
        await self._jobs.join()

    async def run(self) -> None:
        while True:
            job = await self._jobs.get()
            try:
                if isinstance(job, PublishBatch):
                    await self._publish(job)
                else:
                    await self._finish(job)
            except Exception:
                logger.exception("publishing failed, going on")
            finally:
                self._jobs.task_done()

    async def _publish(self, job: PublishBatch) -> None:
        """One batch that fails (Telegram down, a bad offer) costs that batch's messages: the next
        digest may take its offers, and the rest goes on."""
        try:
            sent, refused = await publish_batch(
                self._notifier, self._allowed, job.products, job.synced, self._drops
            )
        except Exception:
            job.failed.append(len(job.products))
            logger.exception("a batch of %d products failed, going on", len(job.products))
            return
        job.store["sent"] += sent
        job.store["refused"] += refused

    async def _finish(self, job: FinishRound) -> None:
        # Every live offer is checked once more, which also retries an edit that failed.
        await end_offers(self._notifier, self._allowed, EndOffersCommand())
        await tell_untold_drops(self._notifier, self._drops)
        for name, store in job.totals.items():
            logger.info("%s: %s", name, describe(store))
        everything = sum(job.totals.values(), Counter[str]())
        logger.info(
            "round done in %.0f s (%s): %s",
            time.monotonic() - job.started,
            ", ".join(store.name for store in job.stores),
            describe(everything),
        )
        if job.failed:
            logger.warning(
                "round ended with %d batch failed (%d products)", len(job.failed), sum(job.failed)
            )


async def scrape_round(stores: Sequence[StoreScraper], publisher: Publisher) -> dict[str, int]:
    """One round over `stores`: in production the stores of a round are one, so a slow or failing
    store never holds back the others. It reads and saves; the messages are the publisher's.
    Gives the products it read from each store."""
    started = time.monotonic()
    failed: list[int] = []
    # By store: products, price changes, offers sent and offers refused.
    totals: dict[str, Counter[str]] = {}

    async def saved(products: list[ScrapedProduct]) -> None:
        """One batch that fails (a database blink, a bad product) costs that batch: the products
        the next round reads again are saved then, and the rest of this round goes on."""
        try:
            synced = await save_batch(products)
        except Exception:
            failed.append(len(products))
            logger.exception("a batch of %d products failed, going on", len(products))
            return
        store = totals.setdefault(products[0].store, Counter())
        store["products"] += len(products)
        store["changes"] += len(synced.changes)
        publisher.submit(PublishBatch(products, synced, store, failed))

    async with new_http_client() as http:
        read: set[tuple[str, str]] = set()
        # Each batch is saved as it comes: the bot sees a department as soon as it is read.
        async for products in scrape_all(stores, http):
            read.update((p.store, p.sku) for p in products)
            await saved(products)
        # A store that reads only the top of each department never meets again a product that
        # left it, so the open offers the walk did not read are asked for one by one.
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            open_offers = await list_open_offers_handler(session).handle(ListOpenOffersQuery())
        # The offers of the stores this round did not read are not its to count.
        names = {store.name for store in stores}
        open_offers = {store: skus for store, skus in open_offers.items() if store in names}
        unread = {
            store: [sku for sku in skus if (store, sku) not in read]
            for store, skus in open_offers.items()
        }
        unread = {store: skus for store, skus in unread.items() if skus}
        seen = {
            store: [sku for sku in skus if (store, sku) in read]
            for store, skus in open_offers.items()
        }
        gone: dict[str, list[str]] = {}
        if unread:
            async for reread in scrape_products_all(stores, http, unread):
                if reread.found:
                    seen.setdefault(reread.store, []).extend(p.sku for p in reread.found)
                    await saved(reread.found)
                gone.setdefault(reread.store, []).extend(reread.gone)
    # A product read again starts its count over; one the store stopped selling adds a miss.
    if seen or gone:
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            await record_misses_handler(session).handle(RecordMissesCommand(seen=seen, gone=gone))
    everything = sum(totals.values(), Counter[str]())
    logger.info(
        "round saved in %.0f s (%s): %d products, %d price changes",
        time.monotonic() - started,
        ", ".join(store.name for store in stores),
        everything["products"],
        everything["changes"],
    )
    publisher.submit(FinishRound(stores, started, totals, failed))
    return {store.name: totals.get(store.name, Counter())["products"] for store in stores}


def describe(counts: Counter[str]) -> str:
    return (
        f"{counts['products']} products, {counts['changes']} price changes, "
        f"{counts['sent']} offers sent, {counts['refused']} refused"
    )


def interval_of(store: StoreScraper, general_minutes: int) -> int:
    """How often a store is read: its own interval, or the general one."""
    if store.interval_minutes is None:
        return general_minutes
    if store.interval_minutes < 1:
        raise ValueError(f"{store.name}: interval_minutes must be at least 1")
    return store.interval_minutes


def mark_round(store: str, interval_minutes: int) -> None:
    """The mark says the interval of its store, so the healthcheck waits as long as it should."""
    ROUND_MARKS.mkdir(parents=True, exist_ok=True)
    (ROUND_MARKS / store).write_text(str(interval_minutes))


def reset_round_marks(marks: Path, stores: Sequence[StoreScraper], general_minutes: int) -> None:
    """A fresh start: a mark of a store that was taken off would turn the worker unhealthy, and
    each store has its whole limit before the healthcheck complains."""
    shutil.rmtree(marks, ignore_errors=True)
    marks.mkdir(parents=True)
    for store in stores:
        (marks / store.name).write_text(str(interval_of(store, general_minutes)))


def rest_seconds(interval_minutes: int, elapsed: float) -> float:
    """The pause before a store's next round: the interval counts from the start of the round, so
    a long round does not push the next one back."""
    interval = interval_minutes * 60
    return max(interval - elapsed, interval * MIN_REST_SHARE)


async def scrape_forever(
    interval_minutes: int,
    round_limit_seconds: float,
    stores: Sequence[StoreScraper],
    publisher: Publisher,
) -> None:
    while True:
        started = time.monotonic()
        # A failed round (the database restarting, say) is logged; the next one runs on time.
        # One that hangs is cancelled at its limit, so a stuck request cannot stop the worker.
        try:
            async with asyncio.timeout(round_limit_seconds):
                read = await scrape_round(stores, publisher)
            # A store that failed is logged and skipped by the round, so only a store that gave
            # products counts as having done its round.
            for store in stores:
                if read.get(store.name):
                    mark_round(store.name, interval_minutes)
        except TimeoutError:
            logger.error(
                "scraping round exceeded its limit of %.0f s and was cancelled", round_limit_seconds
            )
        except Exception:
            logger.exception("scraping round failed")
        await asyncio.sleep(rest_seconds(interval_minutes, time.monotonic() - started))


async def scrape_stores(
    notifier: Notifier, interval_minutes: int, allowed: Sequence[int], round_limit_seconds: float
) -> None:
    """A loop for each store, with its own rounds, limit, interval and pauses: a store that hangs
    or fails costs its own round, and a new store in STORES needs no change here."""
    # Two rounds of the slowest store: one that fails a round does not leave the digest.
    longest = max((interval_of(store, interval_minutes) for store in STORES), default=0)
    pool = OfferPool(keep_seconds=2 * 60 * longest)
    drops = DropBudget(DROPS_PER_HOUR, DROPS_WINDOW_SECONDS)
    publisher = Publisher(notifier, allowed, drops, pool)
    await asyncio.gather(
        publisher.run(),
        digest_forever(notifier, allowed, pool),
        *(
            scrape_forever(
                interval_of(store, interval_minutes), round_limit_seconds, [store], publisher
            )
            for store in STORES
        ),
    )


async def search_products(query: SearchProductsQuery) -> list[ProductContract]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await search_products_handler(session).handle(query)


async def search_discounted_products(query: SearchDiscountedProductsQuery) -> list[ProductContract]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await search_discounted_products_handler(session).handle(query)


async def list_categories(query: ListCategoriesQuery) -> list[CategoryContract]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await list_categories_handler(session).handle(query)


async def subscribe_chat(command: SubscribeChatCommand) -> None:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        await subscribe_chat_handler(session).handle(command)


async def unsubscribe_chat(command: UnsubscribeChatCommand) -> None:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        await unsubscribe_chat_handler(session).handle(command)


async def create_topic(command: CreateTopicCommand) -> TopicContract:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await create_topic_handler(session).handle(command)


async def update_topic(command: UpdateTopicCommand) -> TopicContract | None:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await update_topic_handler(session).handle(command)


async def delete_topic(command: DeleteTopicCommand) -> bool:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await delete_topic_handler(session).handle(command)


async def list_topics(query: ListTopicsQuery) -> list[TopicContract]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await list_topics_handler(session).handle(query)


async def backfill_topic(command: BackfillTopicCommand) -> TopicOffers | None:
    async with AsyncSession(get_engine(), expire_on_commit=False) as session:
        return await backfill_topic_handler(session).handle(command)


async def fill_topic(
    notifier: Notifier, allowed: Sequence[int], chat_id: int, thread_id: int
) -> None:
    # A topic just made or changed gets the offers the database holds, not an empty page.
    async with PUBLISHING:
        offers = await backfill_topic(BackfillTopicCommand(chat_id=chat_id, thread_id=thread_id))
        if offers is not None:
            await publish_digest(notifier, allowed, offers, lima_now())


async def forget_chat(chat_id: int) -> None:
    await unsubscribe_chat(UnsubscribeChatCommand(chat_id=chat_id))


async def pause_topic(chat_id: int, thread_id: int) -> None:
    # A paused topic is not selected for again; /tema reanudar brings it back.
    await update_topic(UpdateTopicCommand(chat_id=chat_id, thread_id=thread_id, enabled=False))


def dispatcher_data(
    allowed: Sequence[int], fill_topic: Callable[[int, int], Awaitable[None]], notifier: Notifier
) -> dict[str, object]:
    """What aiogram gives the handlers, by the name of their parameter."""
    return {
        "allowed_chat_ids": allowed,
        "notifier": notifier,
        "search_products": search_products,
        "search_discounted_products": search_discounted_products,
        "list_categories": list_categories,
        "subscribe_chat": subscribe_chat,
        "unsubscribe_chat": unsubscribe_chat,
        "create_topic": create_topic,
        "update_topic": update_topic,
        "delete_topic": delete_topic,
        "list_topics": list_topics,
        "fill_topic": fill_topic,
    }


def warn_if_nobody_is_allowed(allowed: Sequence[int]) -> None:
    if not allowed:
        logger.warning("TELEGRAM_CHAT_IDS is empty: the bot answers no chat, so no topic is made")


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    reset_round_marks(ROUND_MARKS, STORES, settings.scrape_interval_minutes)
    limit = settings.scrape_round_limit_minutes * 60
    if not STORES:
        logger.warning("no store in src/scraping/stores: the rounds find nothing")
    interval = settings.scrape_interval_minutes
    if not settings.telegram_bot_token:
        logger.warning("TELEGRAM_BOT_TOKEN is empty: no bot, the price changes are only logged")
        await asyncio.gather(heartbeat(), scrape_stores(LogNotifierAdapter(), interval, (), limit))
        return
    allowed = settings.telegram_chat_ids
    warn_if_nobody_is_allowed(allowed)
    # The chats of the list get the price changes with no /start, unless they said /stop.
    for chat_id in allowed:
        await subscribe_chat(SubscribeChatCommand(chat_id=chat_id, only_if_new=True))

    async def subscribed_chats() -> list[int]:
        # A chat taken off the list stops getting messages even if it said /start before.
        async with AsyncSession(get_engine(), expire_on_commit=False) as session:
            chats = await list_subscribers_handler(session).handle(ListSubscribersQuery())
        return [c for c in chats if not allowed or c in allowed]

    bot = Bot(settings.telegram_bot_token)
    try:
        await bot.set_my_commands(COMMANDS)
    except TelegramAPIError:
        logger.exception("could not register the bot commands, going on without the menu")
    notifier = TelegramNotifierAdapter(bot, subscribed_chats, forget_chat, pause_topic)

    async def fill_topic_of(chat_id: int, thread_id: int) -> None:
        await fill_topic(notifier, allowed, chat_id, thread_id)

    dispatcher = Dispatcher()
    dispatcher.workflow_data.update(dispatcher_data(allowed, fill_topic_of, notifier))
    dispatcher.include_router(router)
    dispatcher.include_router(topic_router)
    await asyncio.gather(
        heartbeat(),
        scrape_stores(notifier, interval, allowed, limit),
        poll(dispatcher, bot),
    )


if __name__ == "__main__":
    asyncio.run(main())
