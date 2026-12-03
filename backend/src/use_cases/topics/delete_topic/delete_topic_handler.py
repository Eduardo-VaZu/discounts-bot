from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.delete_topic.delete_topic_command import DeleteTopicCommand


class DeleteTopicHandler(Handler[DeleteTopicCommand, bool]):
    """Forgets a topic and what it published; False when it was not saved."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: DeleteTopicCommand) -> bool:
        async def work(repositories: Repositories) -> bool:
            topic = await repositories.topics.find_by_chat_and_thread(
                message.chat_id, message.thread_id
            )
            if topic is None:
                return False
            await repositories.topics.remove(topic)
            return True

        return await self._unit_of_work.execute(work)
