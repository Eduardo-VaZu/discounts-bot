from abc import abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from src.persistency.models import SentOffer
from src.persistency.repositories.base_repository import BaseRepository

# Re-reads in a row that miss a product before its offer ends.
MISSES_BEFORE_END = 3


@dataclass(frozen=True)
class SentRecord:
    """What a topic remembers of an offer it published."""

    price: Decimal
    message_id: int | None = None
    position: int = 0
    block: str | None = None
    percent: int | None = None


@dataclass(frozen=True)
class PublishedPrice:
    """The price a topic last published a product at, and whether that offer has ended."""

    price: Decimal
    ended: bool


@dataclass(frozen=True)
class LiveOffer:
    """An offer a topic still shows, by the name its store gives the product, folded."""

    name: str
    store: str
    price: Decimal
    url: str


class SentOfferRepository(BaseRepository[SentOffer]):
    @abstractmethod
    async def find_prices(
        self, topic_id: UUID, store: str, skus: Sequence[str]
    ) -> dict[str, PublishedPrice]:
        """What the topic last published each of these skus at; a sku it never published is
        missing."""

    @abstractmethod
    async def find_live_by_names(self, topic_id: UUID, names: Sequence[str]) -> list[LiveOffer]:
        """The offers the topic published and that have not ended, of the products of any store
        with one of these names, which come folded."""

    @abstractmethod
    async def upsert_prices(
        self, topic_id: UUID, records: Mapping[tuple[str, str], SentRecord]
    ) -> None:
        """Remembers what the topic published, by (store, sku); a saved record is replaced and
        its offer is live again, with no misses."""

    @abstractmethod
    async def find_to_end(self, keys: Sequence[tuple[str, str]] | None) -> list[SentOffer]:
        """The live offers, with a known message, that must end: their product costs more now
        than when the offer was published, or `MISSES_BEFORE_END` re-reads in a row did not find
        it buyable. Only the offers of these (store, sku), or every live offer when `keys` is
        None."""

    @abstractmethod
    async def record_misses(
        self, seen: Mapping[str, Sequence[str]], gone: Mapping[str, Sequence[str]]
    ) -> None:
        """Counts a re-read: the live offers of the `seen` skus (by store) go back to 0 misses
        and those of the `gone` skus get one more."""

    @abstractmethod
    async def find_open_skus(self, window: timedelta) -> dict[str, list[str]]:
        """The skus, by store, of the live offers with a known message published in the last
        `window` by the database clock, each once however many topics published it. A row with
        no time is left out."""

    @abstractmethod
    async def mark_ended(self, ids: Sequence[UUID]) -> None:
        """Flags these offers as ended, once their message was edited."""

    @abstractmethod
    async def find_message(self, topic_id: UUID, message_id: int) -> list[SentOffer]:
        """The offers a topic published in one message, in their order."""

    @abstractmethod
    async def find_since(self, topic_id: UUID, window: timedelta) -> list[SentOffer]:
        """The offers the topic published in the last `window`, by the database clock; a row with
        no time is left out."""

    @abstractmethod
    async def count_since(self, topic_id: UUID, window: timedelta) -> int:
        """How many offers the topic published in the last `window`, by the database clock. A
        row with no time (saved before it was kept) is not counted."""
