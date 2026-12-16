from abc import abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from src.persistency.models import SentOffer
from src.persistency.repositories.base_repository import BaseRepository


@dataclass(frozen=True)
class SentRecord:
    """What a topic remembers of an offer it published."""

    price: Decimal
    message_id: int | None = None
    position: int = 0
    block: str | None = None
    percent: int | None = None


class SentOfferRepository(BaseRepository[SentOffer]):
    @abstractmethod
    async def find_prices(
        self, topic_id: UUID, store: str, skus: Sequence[str]
    ) -> dict[str, Decimal]:
        """The price each of these skus had when the topic last published it; a sku it never
        published is missing."""

    @abstractmethod
    async def upsert_prices(
        self, topic_id: UUID, records: Mapping[tuple[str, str], SentRecord]
    ) -> None:
        """Remembers what the topic published, by (store, sku); a saved record is replaced and
        its offer is live again."""

    @abstractmethod
    async def find_open_below(self, store: str, prices: Mapping[str, Decimal]) -> list[SentOffer]:
        """The live offers, with a known message, of this store that were published at a price
        under the one the sku has now."""

    @abstractmethod
    async def find_open_skus(self, window: timedelta) -> dict[str, list[str]]:
        """The skus, by store, of the live offers with a known message published in the last
        `window` by the database clock, each once however many topics published it. A row with
        no time is left out."""

    @abstractmethod
    async def mark_ended(self, ids: Sequence[UUID]) -> None:
        """Flags these offers as ended, so they are not ended twice."""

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
