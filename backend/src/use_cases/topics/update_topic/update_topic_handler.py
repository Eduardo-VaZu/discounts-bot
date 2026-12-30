from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.topic_contract import TopicContract
from src.use_cases.topics.topic_mapper import to_topic_contract
from src.use_cases.topics.update_topic.update_topic_command import UpdateTopicCommand


class UpdateTopicHandler(Handler[UpdateTopicCommand, TopicContract | None]):
    """Changes the rules of a topic, or pauses and resumes it; None when it is not saved."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: UpdateTopicCommand) -> TopicContract | None:
        async def work(repositories: Repositories) -> TopicContract | None:
            topic = await repositories.topics.find_by_chat_and_thread(
                message.chat_id, message.thread_id
            )
            if topic is None:
                return None
            if message.name is not None:
                topic.name = message.name
            if message.min_percent is not None:
                topic.min_percent = message.min_percent
            if message.max_percent is not None:
                topic.max_percent = message.max_percent
            if message.categories is not None:
                topic.categories = list(message.categories)
            if message.above_price is not None:
                topic.above_price = message.above_price
            if message.max_price is not None:
                topic.max_price = message.max_price
            if message.enabled is not None:
                topic.enabled = message.enabled
            return to_topic_contract(await repositories.topics.save(topic))

        return await self._unit_of_work.execute(work)
