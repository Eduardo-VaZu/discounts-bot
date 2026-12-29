from src.persistency.repositories.sent_offer import SentRecord
from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.mark_offers_published.mark_offers_published_command import (
    MarkOffersPublishedCommand,
)


class MarkOffersPublishedHandler(Handler[MarkOffersPublishedCommand, None]):
    """Records what a topic published, once Telegram delivered it, so it is not sent again at
    the same price. Does nothing when the topic was deleted meanwhile."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: MarkOffersPublishedCommand) -> None:
        async def work(repositories: Repositories) -> None:
            if await repositories.topics.find_by_id(message.topic_id) is None:
                return
            await repositories.sent_offers.upsert_prices(
                message.topic_id,
                {
                    (p.store, p.sku): SentRecord(
                        price=p.price,
                        message_id=p.message_id,
                        position=p.position,
                        block=p.block,
                        percent=p.percent,
                        heading=p.heading,
                    )
                    for p in message.prices
                },
            )

        await self._unit_of_work.execute(work)
