from abc import abstractmethod
from collections.abc import Mapping, Sequence
from decimal import Decimal
from uuid import UUID

from src.persistency.models import SentOffer
from src.persistency.repositories.base_repository import BaseRepository


class SentOfferRepository(BaseRepository[SentOffer]):
    @abstractmethod
    async def find_prices(
        self, topic_id: UUID, store: str, skus: Sequence[str]
    ) -> dict[str, Decimal]:
        """The price each of these skus had when the topic last published it; a sku it never
        published is missing."""

    @abstractmethod
    async def upsert_prices(
        self, topic_id: UUID, prices: Mapping[tuple[str, str], Decimal]
    ) -> None:
        """Remembers what the topic published, by (store, sku); a saved price is replaced."""
