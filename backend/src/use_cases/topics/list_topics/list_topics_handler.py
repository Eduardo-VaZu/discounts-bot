from src.persistency.repositories import TopicRepository
from src.use_cases.shared import Handler
from src.use_cases.topics.list_topics.list_topics_query import ListTopicsQuery
from src.use_cases.topics.topic_contract import TopicContract
from src.use_cases.topics.topic_mapper import to_topic_contract


class ListTopicsHandler(Handler[ListTopicsQuery, list[TopicContract]]):
    """The topics of a chat, the biggest discounts first. A read: no transaction."""

    def __init__(self, topics: TopicRepository) -> None:
        self._topics = topics

    async def handle(self, message: ListTopicsQuery) -> list[TopicContract]:
        return [to_topic_contract(t) for t in await self._topics.find_by_chat(message.chat_id)]
