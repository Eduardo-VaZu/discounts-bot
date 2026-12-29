"""The scraping round and the data the worker gives the dispatcher. The database, the stores and
Telegram are fakes: what is under test is how the worker wires them."""

import asyncio
import logging
from collections import Counter
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import datetime
from decimal import Decimal
from inspect import signature
from pathlib import Path
from types import TracebackType
from uuid import UUID, uuid4

import pytest

from src import worker
from src.bot import router
from src.bot.allowed_chat import allowed_chat
from src.bot.messages import (
    digest_line,
    digest_text,
    digest_title,
    ended_line,
    ended_text,
    more_drops_text,
    offer_text,
)
from src.bot.topic_router import router as topic_router
from src.notifications import Notifier
from src.scraping import Reread, StoreScraper
from src.scraping.stores.vtex import VtexScraper
from src.use_cases.products import ProductContract
from src.use_cases.products.sync_products import (
    PriceChange,
    ScrapedProduct,
    SyncProductsCommand,
    SyncResult,
)
from src.use_cases.topics.backfill_topic import BackfillTopicCommand
from src.use_cases.topics.end_offers import EndedBlock, EndedMessage, EndOffersCommand
from src.use_cases.topics.list_open_offers import ListOpenOffersQuery
from src.use_cases.topics.mark_offers_ended import MarkOffersEndedCommand
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
from src.use_cases.topics.record_misses import RecordMissesCommand
from src.use_cases.topics.select_topic_offers import (
    OfferPrice,
    SelectTopicOffersCommand,
    TopicOffers,
)

CHAT = -1001234567890
THREAD = 7

SCRAPED = ScrapedProduct(
    store="plazavea",
    sku="1",
    name="Laptop",
    url="https://example.com/1",
    category="Tecnologia",
    price=Decimal(10),
    list_price=Decimal(100),
)
CONTRACT = ProductContract(
    store="plazavea",
    name="Laptop",
    category="Tecnologia",
    url="https://example.com/1",
    price=Decimal(10),
    list_price=Decimal(100),
)
DROP = PriceChange(product=CONTRACT, old_price=Decimal(20), sku="1")
DROPPED = SyncResult(changes=[DROP])
PRICES = [OfferPrice(store="plazavea", sku="1", price=Decimal(10))]
OFFERS = TopicOffers(
    topic_id=uuid4(),
    topic_name="TECNO",
    chat_id=CHAT,
    thread_id=THREAD,
    products=[CONTRACT],
    prices=PRICES,
)
NOON = datetime(2026, 12, 29, 12, 0)


def digest_of(*products: ProductContract) -> str:
    """The digest of TECNO at noon, for products already in the order of their stores."""
    return digest_text(
        digest_title("TECNO", NOON, len(products)), [(p.store, digest_line(p)) for p in products]
    )


class FakeResource:
    """Stands for the HTTP client and the database session: both are only used in `async with`."""

    def __init__(self, *_args: object, **_kwargs: object) -> None: ...

    async def __aenter__(self) -> FakeResource:
        return self

    async def __aexit__(
        self,
        _kind: type[BaseException] | None,
        _error: BaseException | None,
        _trace: TracebackType | None,
    ) -> None: ...


class FakeSync:
    def __init__(self, changes: list[PriceChange]) -> None:
        self._changes = changes

    async def handle(self, _command: SyncProductsCommand) -> SyncResult:
        return SyncResult(changes=self._changes)


class FakeTopicStep:
    def __init__(
        self, failure: Exception | None, selected: list[SelectTopicOffersCommand] | None
    ) -> None:
        self._failure = failure
        self._selected = selected

    async def handle(self, command: SelectTopicOffersCommand) -> list[TopicOffers]:
        if self._selected is not None:
            self._selected.append(command)
        if self._failure is not None:
            raise self._failure
        return [OFFERS]


class FakeMark:
    def __init__(self, marked: list[MarkOffersPublishedCommand]) -> None:
        self._marked = marked

    async def handle(self, command: MarkOffersPublishedCommand) -> None:
        self._marked.append(command)


class FakeEnd:
    def __init__(self, ended: list[EndedMessage], asked: list[EndOffersCommand]) -> None:
        self._ended = ended
        self._asked = asked

    async def handle(self, command: EndOffersCommand) -> list[EndedMessage]:
        self._asked.append(command)
        return self._ended


class FakeMarkEnded:
    def __init__(self, marked: list[MarkOffersEndedCommand]) -> None:
        self._marked = marked

    async def handle(self, command: MarkOffersEndedCommand) -> None:
        self._marked.append(command)


class FakeMisses:
    def __init__(self, asked: list[RecordMissesCommand]) -> None:
        self._asked = asked

    async def handle(self, command: RecordMissesCommand) -> None:
        self._asked.append(command)


class FakeOpenOffers:
    def __init__(self, skus_by_store: dict[str, list[str]]) -> None:
        self._skus_by_store = skus_by_store

    async def handle(self, _query: ListOpenOffersQuery) -> dict[str, list[str]]:
        return self._skus_by_store


class RecordingNotifier(Notifier):
    def __init__(
        self,
        delivers: bool = True,
        refuses: frozenset[int] = frozenset(),
        edits_work: bool = True,
    ) -> None:
        self._delivers = delivers
        self._edits_work = edits_work
        # The topic messages Telegram refuses, by their 1-based order of arrival.
        self._refuses = refuses
        self._last_id = 700
        self.edits: list[tuple[int, int, str]] = []
        self.chats: list[int] = []
        self.topic_texts: list[tuple[int, int | None, str]] = []

    async def subscribers(self) -> list[int]:
        return self.chats

    async def notify_topic(self, chat_id: int, thread_id: int | None, text: str) -> int | None:
        self.topic_texts.append((chat_id, thread_id, text))
        refused = not self._delivers or len(self.topic_texts) in self._refuses
        return None if refused else self._next_id()

    async def edit_topic_message(self, chat_id: int, message_id: int, text: str) -> bool:
        self.edits.append((chat_id, message_id, text))
        return self._edits_work

    def _next_id(self) -> int:
        self._last_id += 1
        return self._last_id


def publisher() -> worker.Publisher:
    return worker.Publisher(RecordingNotifier(), (), budget(), pool())


def pool() -> worker.OfferPool:
    return worker.OfferPool(keep_seconds=3600)


def budget() -> worker.DropBudget:
    return worker.DropBudget(worker.DROPS_PER_HOUR, worker.DROPS_WINDOW_SECONDS)


async def run_round(
    notifier: Notifier,
    allowed: Sequence[int],
    stores: Sequence[StoreScraper] | None = None,
    drops: worker.DropBudget | None = None,
) -> dict[str, int]:
    """A round and, once it saved its batches, everything the publisher sends of them."""
    publisher = worker.Publisher(notifier, allowed, drops or budget(), pool())
    runner = asyncio.create_task(publisher.run())
    try:
        read = await worker.scrape_round(stores or worker.STORES, publisher)
        await publisher.drain()
    finally:
        runner.cancel()
    return read


async def one_batch(_stores: object, _http: object) -> AsyncIterator[list[ScrapedProduct]]:
    yield [SCRAPED]


def round_with(
    monkeypatch: pytest.MonkeyPatch,
    failure: Exception | None = None,
    marked: list[MarkOffersPublishedCommand] | None = None,
    changes: list[PriceChange] | None = None,
    ended: list[EndedMessage] | None = None,
    asked: list[EndOffersCommand] | None = None,
    open_offers: dict[str, list[str]] | None = None,
    reread: list[ScrapedProduct] | None = None,
    reread_asked: list[dict[str, list[str]]] | None = None,
    gone: list[str] | None = None,
    ended_marked: list[MarkOffersEndedCommand] | None = None,
    misses: list[RecordMissesCommand] | None = None,
    selected: list[SelectTopicOffersCommand] | None = None,
) -> None:
    monkeypatch.setattr(worker, "lima_now", lambda: NOON)
    monkeypatch.setattr(worker, "new_http_client", FakeResource)
    monkeypatch.setattr(worker, "AsyncSession", FakeResource)
    monkeypatch.setattr(worker, "get_engine", lambda: None)
    monkeypatch.setattr(worker, "scrape_all", one_batch)

    async def reread_products(
        _stores: object, _http: object, skus_by_store: dict[str, list[str]]
    ) -> AsyncIterator[Reread]:
        if reread_asked is not None:
            reread_asked.append(skus_by_store)
        if reread or gone:
            yield Reread("plazavea", reread or [], gone or [])

    monkeypatch.setattr(worker, "scrape_products_all", reread_products)

    def open_step(_session: object) -> FakeOpenOffers:
        return FakeOpenOffers(open_offers or {})

    monkeypatch.setattr(worker, "list_open_offers_handler", open_step)

    def sync_step(_session: object) -> FakeSync:
        return FakeSync([DROP] if changes is None else changes)

    def end_step(_session: object) -> FakeEnd:
        return FakeEnd(ended or [], asked if asked is not None else [])

    monkeypatch.setattr(worker, "end_offers_handler", end_step)

    def mark_ended_step(_session: object) -> FakeMarkEnded:
        return FakeMarkEnded(ended_marked if ended_marked is not None else [])

    def misses_step(_session: object) -> FakeMisses:
        return FakeMisses(misses if misses is not None else [])

    monkeypatch.setattr(worker, "mark_offers_ended_handler", mark_ended_step)
    monkeypatch.setattr(worker, "record_misses_handler", misses_step)

    def topic_step(_session: object) -> FakeTopicStep:
        return FakeTopicStep(failure, selected)

    monkeypatch.setattr(worker, "sync_products_handler", sync_step)

    def mark_step(_session: object) -> FakeMark:
        return FakeMark(marked if marked is not None else [])

    monkeypatch.setattr(worker, "select_topic_offers_handler", topic_step)
    monkeypatch.setattr(worker, "mark_offers_published_handler", mark_step)


async def test_a_topic_of_an_allowed_chat_gets_its_offers(monkeypatch: pytest.MonkeyPatch) -> None:
    round_with(monkeypatch)
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT,))

    assert notifier.topic_texts == [(CHAT, THREAD, offer_text(CONTRACT))]


async def test_with_no_allow_list_every_topic_gets_its_offers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch)
    notifier = RecordingNotifier()

    await run_round(notifier, ())

    assert notifier.topic_texts == [(CHAT, THREAD, offer_text(CONTRACT))]


async def test_a_chat_off_the_allow_list_gets_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    round_with(monkeypatch)
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT + 1,))

    assert notifier.topic_texts == []


async def test_delivered_offers_are_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)

    await run_round(RecordingNotifier(), (CHAT,))

    [command] = marked
    assert command.topic_id == OFFERS.topic_id
    [price] = command.prices
    assert (price.store, price.sku, price.price) == ("plazavea", "1", Decimal(10))
    # What the topic needs to edit the message later: where it is and what it said.
    assert price.message_id == 701
    assert price.block == offer_text(CONTRACT)
    assert price.position == 0


async def test_refused_offers_are_not_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)

    await run_round(RecordingNotifier(delivers=False), (CHAT,))

    assert marked == []


async def test_a_chat_off_the_allow_list_gets_nothing_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)

    await run_round(RecordingNotifier(), (CHAT + 1,))

    assert marked == []


async def test_a_backfill_is_sent_and_recorded_like_a_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    sent, refused = RecordingNotifier(), RecordingNotifier(delivers=False)

    await worker.publish_topic_offers(sent, (CHAT,), OFFERS)
    await worker.publish_topic_offers(refused, (CHAT,), OFFERS)
    await worker.publish_topic_offers(sent, (CHAT + 1,), OFFERS)

    assert len(marked) == 1
    assert sent.topic_texts == [(CHAT, THREAD, offer_text(CONTRACT))]
    assert refused.topic_texts == [(CHAT, THREAD, offer_text(CONTRACT))]


def deal(
    sku: str, price: int, image: str | None = "https://x/p.jpg"
) -> tuple[ProductContract, OfferPrice]:
    product = CONTRACT.model_copy(
        update={"name": f"Laptop {sku}", "price": Decimal(price), "image_url": image}
    )
    return product, OfferPrice(store="plazavea", sku=sku, price=Decimal(price))


def offers_of(*deals: tuple[ProductContract, OfferPrice]) -> TopicOffers:
    return TopicOffers(
        topic_id=uuid4(),
        topic_name="TECNO",
        chat_id=CHAT,
        thread_id=THREAD,
        products=[p for p, _ in deals],
        prices=[o for _, o in deals],
    )


async def test_every_offer_goes_as_its_own_text_even_with_a_picture(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    first, second = deal("1", 30), deal("2", 80)
    notifier = RecordingNotifier()

    await worker.publish_topic_offers(notifier, (CHAT,), offers_of(first, second))

    assert notifier.topic_texts == [(CHAT, THREAD, offer_text(p)) for p in (first[0], second[0])]
    prices = [p for command in marked for p in command.prices]
    assert [(p.sku, p.message_id, p.position) for p in prices] == [("1", 701, 0), ("2", 702, 0)]
    assert [p.block for p in prices] == [offer_text(first[0]), offer_text(second[0])]


async def test_an_offer_telegram_refuses_stays_unrecorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    notifier = RecordingNotifier(delivers=False)

    await worker.publish_topic_offers(notifier, (CHAT,), offers_of(deal("1", 30)))

    assert len(notifier.topic_texts) == 1
    assert marked == []


async def test_a_batch_is_one_message_per_offer_and_each_one_is_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    deals = [deal(str(n), 10 + n, image=None if n % 2 else "https://x/p.jpg") for n in range(5)]
    notifier = RecordingNotifier()

    await worker.publish_topic_offers(notifier, (CHAT,), offers_of(*deals))

    assert [t for _, _, t in notifier.topic_texts] == [offer_text(d[0]) for d in deals]
    # No message holds two offers: every recorded offer has a message of its own.
    prices = [p for command in marked for p in command.prices]
    recorded = [p.message_id for p in prices]
    assert len(recorded) == len(set(recorded)) == 5
    assert [p.sku for p in prices] == ["0", "1", "2", "3", "4"]


async def test_each_offer_is_recorded_on_its_own_as_soon_as_it_is_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    deals = [deal(str(n), 10 + n) for n in range(3)]

    await worker.publish_topic_offers(RecordingNotifier(), (CHAT,), offers_of(*deals))

    # One command per offer, so a restart in the middle of a batch loses none of the sent ones.
    assert [[p.sku for p in command.prices] for command in marked] == [["0"], ["1"], ["2"]]


async def test_a_refused_offer_between_accepted_ones_does_not_stop_the_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    notifier = RecordingNotifier(refuses=frozenset({2}))

    await worker.publish_topic_offers(
        notifier, (CHAT,), offers_of(*(deal(str(n), 10 + n) for n in range(3)))
    )

    assert len(notifier.topic_texts) == 3
    assert [p.sku for command in marked for p in command.prices] == ["0", "2"]


async def test_a_topic_that_refuses_three_in_a_row_is_left_alone_for_the_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    notifier = RecordingNotifier(delivers=False)

    await worker.publish_topic_offers(
        notifier, (CHAT,), offers_of(*(deal(str(n), 10 + n) for n in range(5)))
    )

    assert len(notifier.topic_texts) == worker.REFUSALS_BEFORE_SKIP == 3
    assert marked == []


async def test_an_accepted_offer_resets_the_count_of_refusals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    notifier = RecordingNotifier(refuses=frozenset({1, 2, 4, 5}))

    await worker.publish_topic_offers(
        notifier, (CHAT,), offers_of(*(deal(str(n), 10 + n) for n in range(6)))
    )

    assert len(notifier.topic_texts) == 6
    assert [p.sku for command in marked for p in command.prices] == ["2", "5"]


def backfill_returning(monkeypatch: pytest.MonkeyPatch, offers: TopicOffers | None) -> None:
    async def backfill_topic(_command: BackfillTopicCommand) -> TopicOffers | None:
        return offers

    monkeypatch.setattr(worker, "backfill_topic", backfill_topic)


async def test_a_filled_topic_gets_its_offers_and_they_are_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    backfill_returning(monkeypatch, OFFERS)
    notifier = RecordingNotifier()

    await worker.fill_topic(notifier, (CHAT,), CHAT, THREAD)

    assert notifier.topic_texts == [(CHAT, THREAD, digest_of(CONTRACT))]
    [command] = marked
    assert command.topic_id == OFFERS.topic_id
    assert [(p.store, p.sku, p.price) for p in command.prices] == [("plazavea", "1", Decimal(10))]


async def test_a_refused_fill_records_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    backfill_returning(monkeypatch, OFFERS)
    notifier = RecordingNotifier(delivers=False)

    await worker.fill_topic(notifier, (CHAT,), CHAT, THREAD)

    assert len(notifier.topic_texts) == 1
    assert marked == []


async def test_a_fill_for_a_chat_off_the_allow_list_sends_and_records_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    backfill_returning(monkeypatch, OFFERS)
    notifier = RecordingNotifier()

    await worker.fill_topic(notifier, (CHAT + 1,), CHAT, THREAD)

    assert notifier.topic_texts == []
    assert marked == []


async def test_a_fill_with_nothing_to_publish_sends_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    backfill_returning(monkeypatch, None)
    notifier = RecordingNotifier()

    await worker.fill_topic(notifier, (CHAT,), CHAT, THREAD)

    assert notifier.topic_texts == []
    assert marked == []


async def test_the_price_drops_are_told_even_when_the_topic_step_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch, failure=RuntimeError("topic step failed"))
    notifier = RecordingNotifier()
    notifier.chats = [42]

    await run_round(notifier, ())

    # The price change is already saved and is not detected again: its message must not be lost.
    assert notifier.topic_texts == [(42, None, offer_text(CONTRACT, Decimal(20)))]


def test_the_dispatcher_data_holds_what_the_topic_commands_ask_for() -> None:
    async def fill_topic(_chat_id: int, _thread_id: int) -> None: ...

    data = worker.dispatcher_data((CHAT,), fill_topic, RecordingNotifier())

    # aiogram gives these by name: a missing one only fails when someone types the command.
    callbacks: Sequence[Callable[..., object]] = [
        allowed_chat,
        *(handler.callback for handler in router.message.handlers),
        *(handler.callback for handler in topic_router.message.handlers),
    ]
    asked = {name for callback in callbacks for name in signature(callback).parameters}
    assert asked - {"message", "command", "bot", "event"} <= set(data)


def rise(old: int, new: int) -> PriceChange:
    product = CONTRACT.model_copy(update={"price": Decimal(new)})
    return PriceChange(product=product, old_price=Decimal(old), sku="1")


async def test_an_offer_whose_price_went_back_up_is_edited_as_ended(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = EndedMessage(
        chat_id=CHAT, message_id=555, blocks=[EndedBlock(store="plazavea", text="a", ended=True)]
    )
    asked: list[EndOffersCommand] = []
    round_with(monkeypatch, changes=[rise(10, 40)], ended=[message], asked=asked)
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT,))

    # The rise ends its offers at once, and the sweep at the end of the round looks at them all.
    assert asked == [EndOffersCommand(keys=[("plazavea", "1")]), EndOffersCommand()]
    assert notifier.edits[0] == (CHAT, 555, ended_text([("a", True)]))


async def test_a_price_drop_asks_to_end_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[EndOffersCommand] = []
    round_with(monkeypatch, asked=asked)

    await run_round(RecordingNotifier(), (CHAT,))

    assert asked == [EndOffersCommand()]  # only the sweep of the end of the round


async def test_a_chat_off_the_allow_list_has_no_message_edited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = EndedMessage(
        chat_id=CHAT, message_id=555, blocks=[EndedBlock(store="plazavea", text="a", ended=True)]
    )
    round_with(monkeypatch, changes=[rise(10, 40)], ended=[message])
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT + 1,))

    assert notifier.edits == []


async def test_an_ended_offer_of_a_digest_is_struck_and_the_message_keeps_its_shape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = EndedMessage(
        chat_id=CHAT,
        message_id=555,
        heading="title",
        blocks=[
            EndedBlock(store="plazavea", text="a", ended=True),
            EndedBlock(store="oechsle", text="b", ended=False),
        ],
    )
    round_with(monkeypatch, changes=[rise(10, 40)], ended=[message])
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT,))

    text = digest_text("title", [("plazavea", ended_line("a")), ("oechsle", "b")])
    assert notifier.edits[0] == (CHAT, 555, text)


async def test_a_digest_is_one_message_grouped_by_store_and_each_offer_is_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    first, second, third = deal("1", 10), deal("2", 20), deal("3", 30)
    second = (
        second[0].model_copy(update={"store": "oechsle"}),
        second[1].model_copy(update={"store": "oechsle"}),
    )
    notifier = RecordingNotifier()

    await worker.publish_digest(notifier, (CHAT,), offers_of(first, second, third), NOON)

    # The store with the best offer goes first, and each store shows its best one first.
    shown = [first[0], third[0], second[0]]
    assert notifier.topic_texts == [(CHAT, THREAD, digest_of(*shown))]
    [command] = marked
    assert [(p.sku, p.message_id, p.position) for p in command.prices] == [
        ("1", 701, 0),
        ("3", 701, 1),
        ("2", 701, 2),
    ]
    assert [p.block for p in command.prices] == [digest_line(p) for p in shown]
    assert {p.heading for p in command.prices} == {digest_title("TECNO", NOON, 3)}


async def test_a_topic_with_a_bigger_cap_gets_its_digest_in_messages_of_20_offers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    notifier = RecordingNotifier()

    await worker.publish_digest(
        notifier, (CHAT,), offers_of(*(deal(str(n), 10 + n) for n in range(25))), NOON
    )

    assert [len(command.prices) for command in marked] == [20, 5]
    assert len(notifier.topic_texts) == 2


async def test_a_digest_refused_or_off_the_allow_list_records_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    off_the_list = RecordingNotifier()

    await worker.publish_digest(RecordingNotifier(delivers=False), (CHAT,), OFFERS, NOON)
    await worker.publish_digest(off_the_list, (CHAT + 1,), OFFERS, NOON)

    assert marked == []
    assert off_the_list.topic_texts == []


async def test_the_digests_choose_among_what_every_store_just_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected: list[SelectTopicOffersCommand] = []
    round_with(monkeypatch, selected=selected)
    other = SCRAPED.model_copy(update={"store": "oechsle", "sku": "9"})
    read = pool()
    read.add([SCRAPED], [])
    read.add([other], [])
    notifier = RecordingNotifier()

    await worker.publish_digests(notifier, (CHAT,), read, NOON)

    [command] = selected
    assert (list(command.products), command.alone) == ([SCRAPED, other], False)
    assert notifier.topic_texts == [(CHAT, THREAD, digest_of(CONTRACT))]


async def test_a_round_sends_at_once_only_what_is_exceptional(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected: list[SelectTopicOffersCommand] = []
    round_with(monkeypatch, selected=selected)

    await run_round(RecordingNotifier(), (CHAT,))

    assert [command.alone for command in selected] == [True]


async def test_only_an_offer_that_just_appeared_or_dropped_goes_out_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected: list[SelectTopicOffersCommand] = []
    round_with(monkeypatch, selected=selected)
    old, new, dropped, risen = (
        SCRAPED.model_copy(update={"sku": sku}) for sku in ("old", "new", "dropped", "risen")
    )
    synced = SyncResult(
        changes=[
            PriceChange(product=CONTRACT, old_price=Decimal(20), sku="dropped"),
            PriceChange(product=CONTRACT, old_price=Decimal(5), sku="risen"),
        ],
        created=frozenset({("plazavea", "new")}),
    )

    await worker.publish_batch(
        RecordingNotifier(), (CHAT,), [old, new, dropped, risen], synced, worker.DropBudget(8)
    )

    [command] = selected
    assert list(command.products) == [new, dropped]


async def test_a_clearance_already_known_waits_for_the_digest(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch, changes=[])
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT,))

    assert notifier.topic_texts == []


async def test_the_digest_log_counts_what_telegram_delivered(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    round_with(monkeypatch)
    read = pool()
    read.add([SCRAPED], [])

    await worker.publish_digests(RecordingNotifier(), (CHAT,), read, NOON)
    await worker.publish_digests(RecordingNotifier(delivers=False), (CHAT,), read, NOON)

    lines = [r.getMessage() for r in caplog.records if r.name == "worker"]
    assert [line.split(",")[0] for line in lines] == [
        "digest: 1 of 1 offers delivered",
        "digest: 0 of 1 offers delivered",
    ]


async def test_a_round_at_night_publishes_nothing_and_leaves_it_to_the_morning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)
    monkeypatch.setattr(worker, "lima_now", lambda: datetime(2026, 12, 29, 3, 0))
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT,))

    assert notifier.topic_texts == []
    assert marked == []


def test_the_topics_publish_from_8_to_the_digest_of_23() -> None:
    def is_open(hour: int, minute: int) -> bool:
        return worker.is_open(datetime(2026, 12, 29, hour, minute))

    assert is_open(8, 0) and is_open(12, 30) and is_open(23, 0)
    assert not is_open(7, 59) and not is_open(23, 1) and not is_open(0, 0)


def test_the_next_digest_is_at_the_next_full_hour() -> None:
    # A second late on purpose: a timer that fires early would give a digest at 9:59.
    assert worker.seconds_to_next_hour(datetime(2026, 12, 29, 9, 59, 30)) == 31
    assert worker.seconds_to_next_hour(datetime(2026, 12, 29, 10, 0, 0)) == 3601


async def test_a_digest_that_fails_does_not_stop_the_next_ones(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    tries: list[datetime] = []
    done = asyncio.Event()

    async def failing(
        _notifier: Notifier, _allowed: Sequence[int], _pool: worker.OfferPool, at: datetime
    ) -> None:
        tries.append(at)
        if len(tries) == 2:
            done.set()
        raise RuntimeError("database down")

    def soon(_now: datetime) -> float:
        return 0

    monkeypatch.setattr(worker, "publish_digests", failing)
    monkeypatch.setattr(worker, "seconds_to_next_hour", soon)
    monkeypatch.setattr(worker, "lima_now", lambda: NOON)
    loop = asyncio.create_task(worker.digest_forever(RecordingNotifier(), (), pool()))
    await asyncio.wait_for(done.wait(), timeout=2)
    loop.cancel()

    assert "digest failed" in caplog.text


def test_the_pool_holds_the_last_read_of_each_offer_and_forgets_the_old_ones() -> None:
    now = [0.0]
    read = worker.OfferPool(keep_seconds=100, clock=lambda: now[0])
    two = SCRAPED.model_copy(update={"sku": "2"})
    read.add([SCRAPED, two], [])

    now[0] = 60
    cheaper = SCRAPED.model_copy(update={"price": Decimal(5)})
    read.add([cheaper], [])
    assert read.offers() == [cheaper, two]

    now[0] = 120
    assert read.offers() == [cheaper]  # no round has read the other one since
    read.add([SCRAPED.model_copy(update={"price": Decimal(100)})], [])
    assert read.offers() == []  # back at its regular price


def test_the_pool_remembers_a_record_low_until_the_price_moves_again() -> None:
    read = pool()
    low = PriceChange(product=CONTRACT, old_price=Decimal(20), sku="1", record_low=True)

    read.add([SCRAPED], [low])
    read.add([SCRAPED], [])
    assert read.record_lows() == frozenset({("plazavea", "1")})

    read.add([SCRAPED], [rise(10, 40)])
    assert read.record_lows() == frozenset()


def told_to_subscribers(notifier: RecordingNotifier) -> list[tuple[int, int | None, str]]:
    """What went to a chat itself, not to a topic: the price drops."""
    return [t for t in notifier.topic_texts if t[1] is None]


def drops_of(count: int) -> list[PriceChange]:
    """Drops of 10%, 11%, ... from a price of 100, so the last one is the biggest."""
    return [
        PriceChange(
            product=CONTRACT.model_copy(update={"name": f"p{n}", "price": Decimal(90 - n)}),
            old_price=Decimal(100),
            sku=str(n),
        )
        for n in range(count)
    ]


async def test_each_price_drop_goes_as_its_own_message_to_each_subscriber(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch, changes=drops_of(2))
    notifier = RecordingNotifier()
    notifier.chats = [42, 43]

    await run_round(notifier, ())

    assert sorted(told_to_subscribers(notifier)) == sorted(
        (chat, None, offer_text(c.product, c.old_price)) for chat in (42, 43) for c in drops_of(2)
    )


async def test_only_the_biggest_drops_of_a_batch_are_told_and_the_rest_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch, changes=drops_of(10))
    notifier = RecordingNotifier()
    notifier.chats = [42]

    await run_round(notifier, ())

    texts = [t for _, _, t in told_to_subscribers(notifier)]
    assert len(texts) == worker.DROPS_SHOWN + 1
    assert "▼19%" in texts[0] and "p9" in texts[0]  # the biggest first
    assert texts[-1] == more_drops_text(2)


async def test_a_round_tells_a_limited_number_of_drops_and_counts_the_rest_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # After a long pause every batch has drops: a chat gets the first ones, then one line.
    monkeypatch.setattr(worker, "DROPS_PER_HOUR", 12)
    round_with(monkeypatch, changes=drops_of(10))

    async def three_batches(_stores: object, _http: object) -> AsyncIterator[list[ScrapedProduct]]:
        for _ in range(3):
            yield [SCRAPED]

    monkeypatch.setattr(worker, "scrape_all", three_batches)
    notifier = RecordingNotifier()
    notifier.chats = [42]

    await run_round(notifier, ())

    texts = [t for _, _, t in told_to_subscribers(notifier)]
    assert len(texts) == 12 + 1
    assert texts[-1] == more_drops_text(30 - 12)
    assert texts.count(more_drops_text(30 - 12)) == 1


async def test_a_chat_that_cannot_be_reached_gets_one_try_and_not_the_rest_of_the_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch, changes=drops_of(5))
    notifier = RecordingNotifier(delivers=False)
    notifier.chats = [42]

    await run_round(notifier, ())

    assert len(told_to_subscribers(notifier)) == 1


async def test_a_rise_is_not_told_as_a_drop(monkeypatch: pytest.MonkeyPatch) -> None:
    round_with(monkeypatch, changes=[rise(10, 40)])
    notifier = RecordingNotifier()
    notifier.chats = [42]

    await run_round(notifier, ())

    assert told_to_subscribers(notifier) == []


async def test_open_offers_the_walk_did_not_read_are_read_again_at_the_end_of_the_round(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    skus_asked: list[dict[str, list[str]]] = []
    # The walk reads plazavea "1"; the open offers are "1" and "9" of plazavea and "5" of oechsle.
    round_with(
        monkeypatch,
        open_offers={"plazavea": ["1", "9"], "oechsle": ["5"]},
        reread_asked=skus_asked,
    )

    await run_round(RecordingNotifier(), (CHAT,))

    assert skus_asked == [{"plazavea": ["9"], "oechsle": ["5"]}]


async def test_no_open_offer_left_to_read_asks_for_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    skus_asked: list[dict[str, list[str]]] = []
    round_with(monkeypatch, open_offers={"plazavea": ["1"]}, reread_asked=skus_asked)

    await run_round(RecordingNotifier(), (CHAT,))

    assert skus_asked == []


async def test_an_offer_whose_product_went_back_up_on_the_reread_is_ended(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    message = EndedMessage(
        chat_id=CHAT, message_id=555, blocks=[EndedBlock(store="plazavea", text="a", ended=True)]
    )
    asked: list[EndOffersCommand] = []
    nine = SCRAPED.model_copy(update={"sku": "9", "price": Decimal(40)})
    up = PriceChange(
        product=CONTRACT.model_copy(update={"price": Decimal(40)}),
        old_price=Decimal(10),
        sku="9",
    )
    round_with(
        monkeypatch,
        changes=[up],
        ended=[message],
        asked=asked,
        open_offers={"plazavea": ["9"]},
        reread=[nine],
    )
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT,))

    # One ending for the walk's batch and one for the re-read batch, each with its own rise, then
    # the sweep of the end of the round.
    assert asked == [EndOffersCommand(keys=[("plazavea", "9")])] * 2 + [EndOffersCommand()]
    assert notifier.edits[0] == (CHAT, 555, ended_text([("a", True)]))


class GatedNotifier(RecordingNotifier):
    """Holds its first send until the test lets it go, like a batch in the middle of its sends."""

    def __init__(self) -> None:
        super().__init__()
        self.first_send = asyncio.Event()
        self.release = asyncio.Event()

    async def notify_topic(self, chat_id: int, thread_id: int | None, text: str) -> int | None:
        self.first_send.set()
        await self.release.wait()
        return await super().notify_topic(chat_id, thread_id, text)


async def test_a_topic_fill_waits_for_the_batch_that_is_being_published(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch)
    started: list[str] = []

    async def backfill_topic(_command: BackfillTopicCommand) -> TopicOffers | None:
        started.append("backfill")
        return None

    monkeypatch.setattr(worker, "backfill_topic", backfill_topic)
    notifier = GatedNotifier()
    batch = asyncio.create_task(
        worker.publish_batch(notifier, (CHAT,), [SCRAPED], DROPPED, worker.DropBudget(8))
    )
    await notifier.first_send.wait()
    fill = asyncio.create_task(worker.fill_topic(notifier, (CHAT,), CHAT, THREAD))

    for _ in range(5):
        await asyncio.sleep(0)
    assert started == []  # it did not read the records while the batch is still sending

    notifier.release.set()
    await asyncio.gather(batch, fill)
    assert started == ["backfill"]


async def test_a_batch_that_fails_does_not_keep_publishing_locked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch, failure=RuntimeError("database down"))
    backfill_returning(monkeypatch, OFFERS)
    notifier = RecordingNotifier()

    with pytest.raises(RuntimeError):
        await worker.publish_batch(notifier, (CHAT,), [SCRAPED], DROPPED, worker.DropBudget(8))
    await asyncio.wait_for(worker.fill_topic(notifier, (CHAT,), CHAT, THREAD), timeout=1)

    assert notifier.topic_texts == [(CHAT, THREAD, digest_of(CONTRACT))]


class FailsOnce:
    """A sync step that raises on its first batch, like a database that blinked."""

    def __init__(self) -> None:
        self.calls = 0

    async def handle(self, command: SyncProductsCommand) -> SyncResult:
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("database blinked")
        return SyncResult(changes=[], created=frozenset((p.store, p.sku) for p in command.products))


async def test_a_batch_that_fails_costs_that_batch_and_not_the_round(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    reread_asked: list[dict[str, list[str]]] = []
    round_with(
        monkeypatch,
        open_offers={"plazavea": ["9"]},
        reread=[SCRAPED.model_copy(update={"sku": "9"})],
        reread_asked=reread_asked,
    )
    syncing = FailsOnce()

    def sync_step(_session: object) -> FailsOnce:
        return syncing

    monkeypatch.setattr(worker, "sync_products_handler", sync_step)

    async def two_batches(_stores: object, _http: object) -> AsyncIterator[list[ScrapedProduct]]:
        yield [SCRAPED]
        yield [SCRAPED.model_copy(update={"sku": "2"})]

    monkeypatch.setattr(worker, "scrape_all", two_batches)
    notifier = RecordingNotifier()

    await run_round(notifier, (CHAT,))

    assert syncing.calls == 3  # the failed batch, the next one and the re-read
    assert len(notifier.topic_texts) == 2  # the second batch and the re-read published
    assert reread_asked == [{"plazavea": ["9"]}]
    assert "1 batch failed" in caplog.text


async def next_rounds(rounds: list[object], count: int) -> None:
    while len(rounds) < count:
        await asyncio.sleep(0.005)


async def test_a_round_that_hangs_is_cancelled_after_its_limit_and_the_next_one_starts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    rounds: list[object] = []

    async def hanging(
        _stores: Sequence[StoreScraper], _publisher: worker.Publisher
    ) -> dict[str, int]:
        rounds.append(object())
        await asyncio.Event().wait()
        return {}

    monkeypatch.setattr(worker, "scrape_round", hanging)
    monkeypatch.setattr(worker, "ROUND_MARKS", tmp_path / "rounds")
    loop = asyncio.create_task(worker.scrape_forever(0, 0.01, worker.STORES, publisher()))

    await asyncio.wait_for(next_rounds(rounds, 2), timeout=2)
    loop.cancel()

    assert "exceeded its limit" in caplog.text
    assert not (tmp_path / "rounds").exists()  # a round that did not finish is not a finished one


async def test_a_round_that_finishes_is_marked_and_one_that_fails_is_not(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rounds: list[object] = []
    done = tmp_path / "rounds"

    async def failing(
        _stores: Sequence[StoreScraper], _publisher: worker.Publisher
    ) -> dict[str, int]:
        rounds.append(object())
        raise RuntimeError("database restarting")

    async def working(
        stores: Sequence[StoreScraper], _publisher: worker.Publisher
    ) -> dict[str, int]:
        rounds.append(object())
        return {store.name: 10 for store in stores}

    monkeypatch.setattr(worker, "ROUND_MARKS", done)
    monkeypatch.setattr(worker, "scrape_round", failing)
    loop = asyncio.create_task(worker.scrape_forever(0, 5, worker.STORES, publisher()))
    await asyncio.wait_for(next_rounds(rounds, 2), timeout=2)
    loop.cancel()
    assert not done.exists()

    monkeypatch.setattr(worker, "scrape_round", working)
    loop = asyncio.create_task(worker.scrape_forever(0, 5, worker.STORES, publisher()))
    await asyncio.wait_for(next_rounds(rounds, 3), timeout=2)
    await asyncio.sleep(0.05)  # the round returns, then the loop marks it
    loop.cancel()
    assert sorted(mark.name for mark in done.iterdir()) == sorted(s.name for s in worker.STORES)


async def test_a_round_logs_one_line_for_each_store_and_one_for_itself(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    round_with(monkeypatch)

    await run_round(RecordingNotifier(), (CHAT,))

    lines = [r.getMessage() for r in caplog.records if r.name == "worker"]
    assert "plazavea: 1 products, 1 price changes, 1 offers sent, 0 refused" in lines
    assert any(
        line.startswith("round done in ")
        and line.endswith("1 products, 1 price changes, 1 offers sent, 0 refused")
        for line in lines
    )


def test_the_http_client_requests_are_not_logged_at_info() -> None:
    worker.configure_logging("info")

    assert logging.getLogger("httpx").level == logging.WARNING
    assert "%(asctime)s" in worker.LOG_FORMAT


def ended_message(*ids: UUID) -> EndedMessage:
    return EndedMessage(
        chat_id=CHAT,
        message_id=555,
        blocks=[EndedBlock(store="plazavea", text="a", ended=True)],
        offer_ids=list(ids),
    )


async def test_an_offer_is_flagged_ended_only_once_its_message_was_edited(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offer = uuid4()
    marked: list[MarkOffersEndedCommand] = []
    round_with(monkeypatch, ended=[ended_message(offer)], ended_marked=marked)

    await run_round(RecordingNotifier(), (CHAT,))

    assert marked == [MarkOffersEndedCommand(ids=[offer])]


async def test_an_offer_whose_edit_telegram_refused_stays_open(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersEndedCommand] = []
    round_with(monkeypatch, ended=[ended_message(uuid4())], ended_marked=marked)
    notifier = RecordingNotifier(edits_work=False)

    await run_round(notifier, (CHAT,))

    assert notifier.edits  # it was tried
    assert marked == []


async def test_the_round_counts_what_it_read_and_what_the_store_no_longer_has(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    misses: list[RecordMissesCommand] = []
    nine = SCRAPED.model_copy(update={"sku": "9"})
    # Open offers: "1" (read by the walk), "9" (re-read), "7" (the store no longer has it).
    round_with(
        monkeypatch,
        open_offers={"plazavea": ["1", "9", "7"]},
        reread=[nine],
        gone=["7"],
        misses=misses,
    )

    await run_round(RecordingNotifier(), (CHAT,))

    assert misses == [RecordMissesCommand(seen={"plazavea": ["1", "9"]}, gone={"plazavea": ["7"]})]


async def test_a_round_with_no_open_offer_counts_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    misses: list[RecordMissesCommand] = []
    round_with(monkeypatch, misses=misses)

    await run_round(RecordingNotifier(), (CHAT,))

    assert misses == []


def test_an_empty_chat_list_is_warned_at_startup(caplog: pytest.LogCaptureFixture) -> None:
    worker.warn_if_nobody_is_allowed([])
    worker.warn_if_nobody_is_allowed([CHAT])

    assert caplog.text.count("TELEGRAM_CHAT_IDS is empty") == 1


async def test_a_round_reads_only_the_stores_it_is_given(monkeypatch: pytest.MonkeyPatch) -> None:
    given: list[list[str]] = []
    misses: list[RecordMissesCommand] = []
    reread_asked: list[dict[str, list[str]]] = []
    # Open offers: "1" of plazavea (read by the walk), "7" of plazavea and "5" of oechsle.
    round_with(
        monkeypatch,
        open_offers={"plazavea": ["1", "7"], "oechsle": ["5"]},
        reread_asked=reread_asked,
        misses=misses,
    )

    async def spy(
        stores: Sequence[StoreScraper], _http: object
    ) -> AsyncIterator[list[ScrapedProduct]]:
        given.append([store.name for store in stores])
        yield [SCRAPED]

    monkeypatch.setattr(worker, "scrape_all", spy)
    plazavea = next(store for store in worker.STORES if store.name == "plazavea")

    await run_round(RecordingNotifier(), (CHAT,), [plazavea])

    assert given == [["plazavea"]]
    assert reread_asked == [{"plazavea": ["7"]}]  # nothing of oechsle is asked or counted
    assert misses == [RecordMissesCommand(seen={"plazavea": ["1"]}, gone={})]


async def test_each_store_has_its_own_loop(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    rounds: list[str] = []

    async def fake_round(
        stores: Sequence[StoreScraper], _publisher: worker.Publisher
    ) -> dict[str, int]:
        assert len(stores) == 1
        rounds.append(stores[0].name)
        if stores[0].name == "plazavea":
            await asyncio.Event().wait()  # a store that never finishes its round
        return {stores[0].name: 1}

    async def others_went_on() -> None:
        while rounds.count("oechsle") < 3:
            await asyncio.sleep(0.005)

    monkeypatch.setattr(worker, "scrape_round", fake_round)
    monkeypatch.setattr(worker, "ROUND_MARKS", tmp_path / "rounds")
    loops = asyncio.create_task(worker.scrape_stores(RecordingNotifier(), 0, (), 5))

    await asyncio.wait_for(others_went_on(), timeout=2)
    loops.cancel()

    assert rounds.count("plazavea") == 1
    assert {store.name for store in worker.STORES} <= set(rounds)


def test_a_store_is_read_again_one_interval_after_its_round_began() -> None:
    assert worker.rest_seconds(60, elapsed=400) == 3200


def test_a_round_longer_than_the_interval_still_gets_a_rest() -> None:
    assert worker.rest_seconds(60, elapsed=5000) == 360  # a tenth of the interval


def test_a_zero_interval_never_rests() -> None:
    assert worker.rest_seconds(0, elapsed=5) == 0


def test_the_drops_budget_is_renewed_when_its_window_ends() -> None:
    now = [0.0]
    drops = worker.DropBudget(5, 100, clock=lambda: now[0])

    assert drops.take(8, at_most=8) == 5
    assert drops.untold == 3
    now[0] = 99
    assert drops.take(8, at_most=8) == 0
    now[0] = 100
    assert drops.take(8, at_most=3) == 3  # a new window: the limit is back
    assert drops.untold == 3 + 8 + 5


def test_the_untold_drops_are_given_once() -> None:
    drops = worker.DropBudget(0)
    drops.take(4, at_most=8)

    assert drops.take_untold() == 4
    assert drops.take_untold() == 0


async def test_the_stores_share_the_drops_they_may_tell_in_a_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker, "DROPS_PER_HOUR", 12)
    round_with(monkeypatch, changes=drops_of(10))
    notifier = RecordingNotifier()
    notifier.chats = [42]
    shared = budget()

    await run_round(notifier, (), drops=shared)
    await run_round(notifier, (), drops=shared)

    texts = [t for _, _, t in told_to_subscribers(notifier)]
    assert len([t for t in texts if "▼" in t]) == 12  # 8, then the 4 that were left
    assert texts.count(more_drops_text(2)) == 1
    assert texts.count(more_drops_text(6)) == 1


async def test_a_round_that_read_nothing_from_a_store_does_not_mark_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rounds: list[object] = []
    marks = tmp_path / "rounds"

    async def reads_one_store(
        _stores: Sequence[StoreScraper], _publisher: worker.Publisher
    ) -> dict[str, int]:
        rounds.append(object())
        return {"plazavea": 7000, "oechsle": 0}  # a store that fails is logged, not raised

    monkeypatch.setattr(worker, "ROUND_MARKS", marks)
    monkeypatch.setattr(worker, "scrape_round", reads_one_store)
    stores = [s for s in worker.STORES if s.name in ("plazavea", "oechsle")]
    loop = asyncio.create_task(worker.scrape_forever(0, 5, stores, publisher()))
    await asyncio.wait_for(next_rounds(rounds, 1), timeout=2)
    await asyncio.sleep(0.05)
    loop.cancel()

    assert [mark.name for mark in marks.iterdir()] == ["plazavea"]


async def test_a_round_gives_the_products_it_read_from_each_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch)

    read = await run_round(RecordingNotifier(), (CHAT,))

    assert read["plazavea"] == 1
    assert sum(read.values()) == 1  # the stores that gave nothing count 0


def test_a_start_leaves_one_fresh_mark_for_each_store_and_no_old_one(tmp_path: Path) -> None:
    marks = tmp_path / "rounds"
    marks.mkdir()
    (marks / "a store that was taken off").touch()

    worker.reset_round_marks(marks, worker.STORES, 60)

    assert sorted(mark.name for mark in marks.iterdir()) == sorted(s.name for s in worker.STORES)


def test_a_store_without_its_own_interval_rests_the_general_one() -> None:
    assert worker.interval_of(VtexScraper("a", "https://a.test"), 60) == 60
    assert worker.interval_of(VtexScraper("a", "https://a.test", interval_minutes=360), 60) == 360


def test_an_interval_under_a_minute_is_refused() -> None:
    with pytest.raises(ValueError, match="a: interval_minutes"):
        worker.interval_of(VtexScraper("a", "https://a.test", interval_minutes=0), 60)


async def test_each_store_loop_rests_its_own_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    started: list[tuple[str, int]] = []

    async def loop(
        interval_minutes: int,
        _limit: float,
        stores: Sequence[StoreScraper],
        _publisher: worker.Publisher,
    ) -> None:
        started.append((stores[0].name, interval_minutes))

    monkeypatch.setattr(worker, "scrape_forever", loop)
    monkeypatch.setattr(
        worker,
        "STORES",
        [
            VtexScraper("fast", "https://fast.test"),
            VtexScraper("slow", "https://slow.test", interval_minutes=360),
        ],
    )

    stores = asyncio.create_task(worker.scrape_stores(RecordingNotifier(), 60, (), 5))
    while len(started) < 2:  # the publisher never ends: wait for the loops, then stop it all
        await asyncio.sleep(0)
    stores.cancel()

    assert sorted(started) == [("fast", 60), ("slow", 360)]


def test_a_mark_keeps_the_interval_of_its_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    marks = tmp_path / "rounds"
    monkeypatch.setattr(worker, "ROUND_MARKS", marks)
    stores = [
        VtexScraper("fast", "https://fast.test"),
        VtexScraper("slow", "https://s.test", interval_minutes=360),
    ]

    worker.reset_round_marks(marks, stores, 60)
    assert (marks / "fast").read_text() == "60"
    assert (marks / "slow").read_text() == "360"

    worker.mark_round("fast", 45)
    assert (marks / "fast").read_text() == "45"


async def test_a_round_ends_while_its_messages_are_still_going_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch)
    notifier = GatedNotifier()
    pub = worker.Publisher(notifier, (CHAT,), budget(), pool())
    runner = asyncio.create_task(pub.run())

    read = await asyncio.wait_for(worker.scrape_round(worker.STORES, pub), timeout=1)
    await notifier.first_send.wait()  # the first message is held by Telegram

    assert read["plazavea"] == 1  # the round is over though nothing was delivered
    assert notifier.topic_texts == []
    notifier.release.set()
    await asyncio.wait_for(pub.drain(), timeout=1)
    runner.cancel()
    assert notifier.topic_texts == [(CHAT, THREAD, offer_text(CONTRACT))]


async def test_a_batch_that_fails_to_publish_does_not_stop_the_publisher(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    calls: list[int] = []

    async def flaky(
        _notifier: Notifier,
        _allowed: Sequence[int],
        products: Sequence[ScrapedProduct],
        _synced: SyncResult,
        _drops: worker.DropBudget,
    ) -> tuple[int, int]:
        calls.append(len(products))
        if len(calls) == 1:
            raise RuntimeError("telegram down")
        return 3, 1

    monkeypatch.setattr(worker, "publish_batch", flaky)
    pub = worker.Publisher(RecordingNotifier(), (), budget(), pool())
    runner = asyncio.create_task(pub.run())
    failed: list[int] = []
    counts = Counter[str]()
    for _ in range(2):
        pub.submit(worker.PublishBatch([SCRAPED], SyncResult(changes=[]), counts, failed))
    await asyncio.wait_for(pub.drain(), timeout=1)
    runner.cancel()

    assert calls == [1, 1]
    assert failed == [1]
    assert counts["sent"] == 3 and counts["refused"] == 1


async def test_a_round_logs_when_it_saved_its_batches(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    round_with(monkeypatch)

    await run_round(RecordingNotifier(), (CHAT,))

    lines = [r.getMessage() for r in caplog.records if r.name == "worker"]
    assert any(
        line.startswith("round saved in ") and line.endswith("1 products, 1 price changes")
        for line in lines
    )
