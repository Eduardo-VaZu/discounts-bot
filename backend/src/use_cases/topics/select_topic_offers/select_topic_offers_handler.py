from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.select_topic_offers.select_for_topic import select_for_topic
from src.use_cases.topics.select_topic_offers.select_topic_offers_command import (
    SelectTopicOffersCommand,
)
from src.use_cases.topics.select_topic_offers.select_topic_offers_contract import TopicOffers


class SelectTopicOffersHandler(Handler[SelectTopicOffersCommand, list[TopicOffers]]):
    """Picks, for each active topic, the offers of a batch it has not published yet. It does not
    remember them: the worker does once they are delivered."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: SelectTopicOffersCommand) -> list[TopicOffers]:
        async def work(repositories: Repositories) -> list[TopicOffers]:
            selected: list[TopicOffers] = []
            for topic in await repositories.topics.find_enabled():
                offers = await select_for_topic(
                    repositories, topic, message.products, message.record_lows, message.alone
                )
                if offers is not None:
                    selected.append(offers)
            return selected

        return await self._unit_of_work.execute(work)
