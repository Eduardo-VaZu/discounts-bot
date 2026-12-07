"""The scraping round and the data the worker gives the dispatcher. The database, the stores and
Telegram are fakes: what is under test is how the worker wires them."""

from collections.abc import AsyncIterator, Callable, Sequence
from decimal import Decimal
from inspect import signature
from types import TracebackType
from uuid import uuid4

import pytest

from src import worker
from src.bot.allowed_chat import allowed_chat
from src.bot.messages import offers_text, price_drops_text
from src.bot.topic_router import router as topic_router
from src.notifications import Notifier
from src.use_cases.products import ProductContract
from src.use_cases.products.sync_products import PriceChange, ScrapedProduct, SyncProductsCommand
from src.use_cases.topics.backfill_topic import BackfillTopicCommand
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedCommand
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
DROP = PriceChange(product=CONTRACT, old_price=Decimal(20))
PRICES = [OfferPrice(store="plazavea", sku="1", price=Decimal(10))]
OFFERS = TopicOffers(
    topic_id=uuid4(), chat_id=CHAT, thread_id=THREAD, products=[CONTRACT], prices=PRICES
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
    async def handle(self, _command: SyncProductsCommand) -> list[PriceChange]:
        return [DROP]


class FakeTopicStep:
    def __init__(self, failure: Exception | None) -> None:
        self._failure = failure

    async def handle(self, _command: SelectTopicOffersCommand) -> list[TopicOffers]:
        if self._failure is not None:
            raise self._failure
        return [OFFERS]


class FakeMark:
    def __init__(self, marked: list[MarkOffersPublishedCommand]) -> None:
        self._marked = marked

    async def handle(self, command: MarkOffersPublishedCommand) -> None:
        self._marked.append(command)


class RecordingNotifier(Notifier):
    def __init__(self, delivers: bool = True) -> None:
        self._delivers = delivers
        self.texts: list[str] = []
        self.topic_texts: list[tuple[int, int, str]] = []

    async def notify(self, text: str) -> None:
        self.texts.append(text)

    async def notify_topic(self, chat_id: int, thread_id: int, text: str) -> bool:
        self.topic_texts.append((chat_id, thread_id, text))
        return self._delivers


async def one_batch(_stores: object, _http: object) -> AsyncIterator[list[ScrapedProduct]]:
    yield [SCRAPED]


def round_with(
    monkeypatch: pytest.MonkeyPatch,
    failure: Exception | None = None,
    marked: list[MarkOffersPublishedCommand] | None = None,
) -> None:
    monkeypatch.setattr(worker, "new_http_client", FakeResource)
    monkeypatch.setattr(worker, "AsyncSession", FakeResource)
    monkeypatch.setattr(worker, "get_engine", lambda: None)
    monkeypatch.setattr(worker, "scrape_all", one_batch)

    def sync_step(_session: object) -> FakeSync:
        return FakeSync()

    def topic_step(_session: object) -> FakeTopicStep:
        return FakeTopicStep(failure)

    monkeypatch.setattr(worker, "sync_products_handler", sync_step)

    def mark_step(_session: object) -> FakeMark:
        return FakeMark(marked if marked is not None else [])

    monkeypatch.setattr(worker, "select_topic_offers_handler", topic_step)
    monkeypatch.setattr(worker, "mark_offers_published_handler", mark_step)


async def test_a_topic_of_an_allowed_chat_gets_its_offers(monkeypatch: pytest.MonkeyPatch) -> None:
    round_with(monkeypatch)
    notifier = RecordingNotifier()

    await worker.scrape_round(notifier, (CHAT,))

    assert notifier.topic_texts == [(CHAT, THREAD, offers_text([CONTRACT]))]


async def test_with_no_allow_list_every_topic_gets_its_offers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    round_with(monkeypatch)
    notifier = RecordingNotifier()

    await worker.scrape_round(notifier, ())

    assert notifier.topic_texts == [(CHAT, THREAD, offers_text([CONTRACT]))]


async def test_a_chat_off_the_allow_list_gets_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    round_with(monkeypatch)
    notifier = RecordingNotifier()

    await worker.scrape_round(notifier, (CHAT + 1,))

    assert notifier.topic_texts == []


async def test_delivered_offers_are_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)

    await worker.scrape_round(RecordingNotifier(), (CHAT,))

    assert marked == [MarkOffersPublishedCommand(topic_id=OFFERS.topic_id, prices=PRICES)]


async def test_refused_offers_are_not_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)

    await worker.scrape_round(RecordingNotifier(delivers=False), (CHAT,))

    assert marked == []


async def test_a_chat_off_the_allow_list_gets_nothing_recorded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marked: list[MarkOffersPublishedCommand] = []
    round_with(monkeypatch, marked=marked)

    await worker.scrape_round(RecordingNotifier(), (CHAT + 1,))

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
    assert sent.topic_texts == [(CHAT, THREAD, offers_text([CONTRACT]))]
    assert refused.topic_texts == [(CHAT, THREAD, offers_text([CONTRACT]))]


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

    assert notifier.topic_texts == [(CHAT, THREAD, offers_text([CONTRACT]))]
    assert marked == [MarkOffersPublishedCommand(topic_id=OFFERS.topic_id, prices=PRICES)]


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

    with pytest.raises(RuntimeError):
        await worker.scrape_round(notifier, ())

    # The price change is already saved and is not detected again: its message must not be lost.
    assert notifier.texts == [price_drops_text([DROP])]


def test_the_dispatcher_data_holds_what_the_topic_commands_ask_for() -> None:
    async def fill_topic(_chat_id: int, _thread_id: int) -> None: ...

    data = worker.dispatcher_data((CHAT,), fill_topic)

    # aiogram gives these by name: a missing one only fails when someone types /tema.
    callbacks: Sequence[Callable[..., object]] = [
        allowed_chat,
        *(handler.callback for handler in topic_router.message.handlers),
    ]
    asked = {name for callback in callbacks for name in signature(callback).parameters}
    assert asked - {"message", "command", "bot", "event"} <= set(data)
