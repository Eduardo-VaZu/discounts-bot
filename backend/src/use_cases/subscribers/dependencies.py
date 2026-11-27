"""Builds this group's handlers from the ports, given a session."""

from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.dependencies import subscriber_repository, unit_of_work
from src.use_cases.subscribers.list_subscribers import ListSubscribersHandler
from src.use_cases.subscribers.subscribe_chat import SubscribeChatHandler
from src.use_cases.subscribers.unsubscribe_chat import UnsubscribeChatHandler


def subscribe_chat_handler(session: AsyncSession) -> SubscribeChatHandler:
    return SubscribeChatHandler(unit_of_work(session))


def unsubscribe_chat_handler(session: AsyncSession) -> UnsubscribeChatHandler:
    return UnsubscribeChatHandler(unit_of_work(session))


def list_subscribers_handler(session: AsyncSession) -> ListSubscribersHandler:
    return ListSubscribersHandler(subscriber_repository(session))
