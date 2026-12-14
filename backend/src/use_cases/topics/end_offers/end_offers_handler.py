from collections import defaultdict
from decimal import Decimal

from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.end_offers.end_offers_command import EndOffersCommand
from src.use_cases.topics.end_offers.end_offers_contract import EndedBlock, EndedMessage


class EndOffersHandler(Handler[EndOffersCommand, list[EndedMessage]]):
    """Ends the published offers whose product costs more now than when they were published, and
    returns the messages that carried them, so they can be edited. An offer ends once."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: EndOffersCommand) -> list[EndedMessage]:
        async def work(repositories: Repositories) -> list[EndedMessage]:
            by_store: dict[str, dict[str, Decimal]] = defaultdict(dict)
            for (store, sku), price in message.prices.items():
                by_store[store][sku] = price
            ending = [
                offer
                for store, prices in by_store.items()
                for offer in await repositories.sent_offers.find_open_below(store, prices)
            ]
            await repositories.sent_offers.mark_ended([o.id for o in ending])
            messages = {(o.topic_id, o.message_id) for o in ending if o.message_id is not None}
            ended: list[EndedMessage] = []
            for topic_id, message_id in sorted(messages, key=str):
                topic = await repositories.topics.find_by_id(topic_id)
                if topic is None:
                    continue
                offers = await repositories.sent_offers.find_message(topic_id, message_id)
                blocks = [EndedBlock(text=o.block, ended=o.ended) for o in offers if o.block]
                ended.append(
                    EndedMessage(chat_id=topic.chat_id, message_id=message_id, blocks=blocks)
                )
            return ended

        return await self._unit_of_work.execute(work)
