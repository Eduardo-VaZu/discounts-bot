from collections.abc import Mapping, Sequence
from datetime import timedelta
from itertools import batched
from uuid import UUID, uuid4

from sqlalchemy import and_, func, or_, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import col, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.models import Product, SentOffer
from src.persistency.repositories.base_repository_adapter import BaseRepositoryAdapter
from src.persistency.repositories.clock import since
from src.persistency.repositories.sent_offer.sent_offer_repository import (
    MISSES_BEFORE_END,
    LiveOffer,
    PublishedPrice,
    SentOfferRepository,
    SentRecord,
)
from src.shared import ACCENTED, PLAIN, fold

# Skus per query: far under the driver's limit of bound parameters.
LOOKUP_CHUNK = 1000


class SentOfferRepositoryAdapter(BaseRepositoryAdapter[SentOffer], SentOfferRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session, SentOffer)

    async def find_prices(
        self, topic_id: UUID, store: str, skus: Sequence[str]
    ) -> dict[str, PublishedPrice]:
        prices: dict[str, PublishedPrice] = {}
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
            prices.update(
                {
                    o.sku: PublishedPrice(o.price, o.ended)
                    for o in (await self._session.exec(statement)).all()
                }
            )
        return prices

    async def find_live_by_names(self, topic_id: UUID, names: Sequence[str]) -> list[LiveOffer]:
        name = func.translate(func.lower(col(Product.name)), ACCENTED, PLAIN)
        found: list[LiveOffer] = []
        for chunk in batched(names, LOOKUP_CHUNK, strict=False):
            statement = (
                select(Product.name, SentOffer.store, col(SentOffer.price), Product.url)
                .join(
                    Product,
                    and_(
                        col(Product.store) == col(SentOffer.store),
                        col(Product.sku) == col(SentOffer.sku),
                    ),
                )
                .where(
                    SentOffer.topic_id == topic_id,
                    col(SentOffer.ended).is_(False),
                    name.in_(chunk),
                )
            )
            found += [
                LiveOffer(fold(written), store, price, url)
                for written, store, price, url in (await self._session.exec(statement)).all()
            ]
        return found

    async def upsert_prices(
        self, topic_id: UUID, records: Mapping[tuple[str, str], SentRecord]
    ) -> None:
        if not records:
            return
        rows = [
            {
                "id": uuid4(),
                "topic_id": topic_id,
                "store": store,
                "sku": sku,
                "price": r.price,
                "message_id": r.message_id,
                "position": r.position,
                "block": r.block,
                "percent": r.percent,
                "ended": False,
                "misses": 0,
                "sent_at": func.clock_timestamp(),
            }
            for (store, sku), r in records.items()
        ]
        statement = insert(SentOffer).values(rows)
        # The unique index decides, so two rounds at once cannot save a product twice.
        statement = statement.on_conflict_do_update(
            constraint="uq_sent_offer_topic_store_sku",
            set_={
                "price": statement.excluded.price,
                "message_id": statement.excluded.message_id,
                "position": statement.excluded.position,
                "block": statement.excluded.block,
                # Published again on its own: it is not in the digest any more.
                "heading": None,
                "percent": statement.excluded.percent,
                "ended": False,
                "misses": 0,
                "sent_at": statement.excluded.sent_at,
            },
        )
        await self._session.exec(statement)

    async def find_to_end(self, keys: Sequence[tuple[str, str]] | None) -> list[SentOffer]:
        statement = (
            select(SentOffer)
            # A product row that is missing (never deleted today) leaves the price test false.
            .join(
                Product,
                and_(
                    col(Product.store) == col(SentOffer.store),
                    col(Product.sku) == col(SentOffer.sku),
                ),
                isouter=True,
            )
            .where(
                col(SentOffer.ended).is_(False),
                col(SentOffer.message_id).is_not(None),
                or_(
                    col(Product.price) > col(SentOffer.price),
                    col(SentOffer.misses) >= MISSES_BEFORE_END,
                ),
            )
            .execution_options(populate_existing=True)
        )
        if keys is None:
            return list((await self._session.exec(statement)).all())
        found: list[SentOffer] = []
        for chunk in batched(keys, LOOKUP_CHUNK, strict=False):
            chunk_statement = statement.where(
                tuple_(col(SentOffer.store), col(SentOffer.sku)).in_(chunk)
            )
            found += (await self._session.exec(chunk_statement)).all()
        return found

    async def record_misses(
        self, seen: Mapping[str, Sequence[str]], gone: Mapping[str, Sequence[str]]
    ) -> None:
        live = col(SentOffer.ended).is_(False)
        for store, skus in seen.items():
            for chunk in batched(skus, LOOKUP_CHUNK, strict=False):
                await self._session.exec(
                    update(SentOffer)
                    .where(
                        col(SentOffer.store) == store,
                        col(SentOffer.sku).in_(chunk),
                        live,
                        col(SentOffer.misses) > 0,
                    )
                    .values(misses=0)
                )
        for store, skus in gone.items():
            for chunk in batched(skus, LOOKUP_CHUNK, strict=False):
                await self._session.exec(
                    update(SentOffer)
                    .where(col(SentOffer.store) == store, col(SentOffer.sku).in_(chunk), live)
                    .values(misses=col(SentOffer.misses) + 1)
                )

    async def find_open_skus(self, window: timedelta) -> dict[str, list[str]]:
        statement = (
            select(SentOffer.store, SentOffer.sku)
            .where(
                col(SentOffer.ended).is_(False),
                col(SentOffer.message_id).is_not(None),
                col(SentOffer.sent_at) >= since(window),
            )
            .distinct()
        )
        skus: dict[str, list[str]] = {}
        for store, sku in (await self._session.exec(statement)).all():
            skus.setdefault(store, []).append(sku)
        return skus

    async def mark_ended(self, ids: Sequence[UUID]) -> None:
        if ids:
            await self._session.exec(
                update(SentOffer).where(col(SentOffer.id).in_(ids)).values(ended=True)
            )

    async def find_message(self, topic_id: UUID, message_id: int) -> list[SentOffer]:
        statement = (
            select(SentOffer)
            .where(SentOffer.topic_id == topic_id, SentOffer.message_id == message_id)
            .order_by(col(SentOffer.position))
            # The rows were just flagged: a copy loaded before would still say they are live.
            .execution_options(populate_existing=True)
        )
        return list((await self._session.exec(statement)).all())

    async def find_since(self, topic_id: UUID, window: timedelta) -> list[SentOffer]:
        statement = select(SentOffer).where(
            SentOffer.topic_id == topic_id, col(SentOffer.sent_at) >= since(window)
        )
        return list((await self._session.exec(statement)).all())

    async def count_since(self, topic_id: UUID, window: timedelta) -> int:
        statement = (
            select(func.count())
            .select_from(SentOffer)
            .where(SentOffer.topic_id == topic_id, col(SentOffer.sent_at) >= since(window))
        )
        return (await self._session.exec(statement)).one()
