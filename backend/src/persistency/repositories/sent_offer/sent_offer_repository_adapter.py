from collections.abc import Mapping, Sequence
from decimal import Decimal
from itertools import batched
from uuid import UUID, uuid4

from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.models import SentOffer
from src.persistency.repositories.base_repository_adapter import BaseRepositoryAdapter
from src.persistency.repositories.sent_offer.sent_offer_repository import SentOfferRepository

# Skus per query: far under the driver's limit of bound parameters.
LOOKUP_CHUNK = 1000


class SentOfferRepositoryAdapter(BaseRepositoryAdapter[SentOffer], SentOfferRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, SentOffer)

    async def find_prices(
        self, topic_id: UUID, store: str, skus: Sequence[str]
    ) -> dict[str, Decimal]:
        prices: dict[str, Decimal] = {}
        for chunk in batched(skus, LOOKUP_CHUNK, strict=False):
            statement = (
                select(SentOffer)
                .where(
                    SentOffer.topic_id == topic_id,
                    SentOffer.store == store,
                    col(SentOffer.sku).in_(chunk),
                )
                # A row loaded before would keep its old price in the session.
                .execution_options(populate_existing=True)
            )
            prices.update({o.sku: o.price for o in (await self._session.exec(statement)).all()})
        return prices

    async def upsert_prices(
        self, topic_id: UUID, prices: Mapping[tuple[str, str], Decimal]
    ) -> None:
        if not prices:
            return
        rows = [
            {"id": uuid4(), "topic_id": topic_id, "store": store, "sku": sku, "price": price}
            for (store, sku), price in prices.items()
        ]
        statement = insert(SentOffer).values(rows)
        # The unique index decides, so two rounds at once cannot save a product twice.
        statement = statement.on_conflict_do_update(
            constraint="uq_sent_offer_topic_store_sku", set_={"price": statement.excluded.price}
        )
        await self._session.exec(statement)
