from src.persistency.repositories import SubscriberRepository
from src.use_cases.shared import Handler
from src.use_cases.subscribers.list_subscribers.list_subscribers_query import ListSubscribersQuery


class ListSubscribersHandler(Handler[ListSubscribersQuery, list[int]]):
    """The ids of the chats that get the price changes. A read: no transaction."""

    def __init__(self, subscribers: SubscriberRepository) -> None:
        self._subscribers = subscribers

    async def handle(self, message: ListSubscribersQuery) -> list[int]:
        return sorted(s.chat_id for s in await self._subscribers.find_to_tell())
