from src.persistency.models import Topic
from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.create_topic.create_topic_command import CreateTopicCommand
from src.use_cases.topics.topic_contract import TopicContract
from src.use_cases.topics.topic_mapper import to_topic_contract


class CreateTopicHandler(Handler[CreateTopicCommand, TopicContract]):
    """Saves the rules of a topic the bot has just created in a forum group."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: CreateTopicCommand) -> TopicContract:
        async def work(repositories: Repositories) -> TopicContract:
            topic = Topic(
                chat_id=message.chat_id,
                thread_id=message.thread_id,
                name=message.name,
                min_percent=message.min_percent,
                max_percent=message.max_percent,
                categories=list(message.categories),
                above_price=message.above_price,
                max_price=message.max_price,
            )
            return to_topic_contract(await repositories.topics.save(topic))

        return await self._unit_of_work.execute(work)
