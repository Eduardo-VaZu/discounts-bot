from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.end_offers.end_offers_command import EndOffersCommand
from src.use_cases.topics.end_offers.end_offers_contract import EndedBlock, EndedMessage


class EndOffersHandler(Handler[EndOffersCommand, list[EndedMessage]]):
    """The messages to edit because an offer in them ended: its product costs more now than when
    it was published, or re-reads stopped finding it. It flags nothing: an offer is flagged once
    its message was edited (see MarkOffersEndedHandler), so a refused edit is found again."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: EndOffersCommand) -> list[EndedMessage]:
        async def work(repositories: Repositories) -> list[EndedMessage]:
            ending = await repositories.sent_offers.find_to_end(message.keys)
            ending_ids = {o.id for o in ending}
            messages = {(o.topic_id, o.message_id) for o in ending if o.message_id is not None}
            ended: list[EndedMessage] = []
            for topic_id, message_id in sorted(messages, key=str):
                topic = await repositories.topics.find_by_id(topic_id)
                if topic is None:
                    continue
                offers = await repositories.sent_offers.find_message(topic_id, message_id)
                ended.append(
                    EndedMessage(
                        chat_id=topic.chat_id,
                        message_id=message_id,
                        heading=next((o.heading for o in offers if o.heading), None),
                        blocks=[
                            EndedBlock(
                                store=o.store, text=o.block, ended=o.ended or o.id in ending_ids
                            )
                            for o in offers
                            if o.block
                        ],
                        offer_ids=[o.id for o in offers if o.id in ending_ids],
                    )
                )
            return ended

        return await self._unit_of_work.execute(work)
