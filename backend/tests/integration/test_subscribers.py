"""The subscribers use cases against <DB_NAME>_test: who /start and /stop leave in the database."""

from collections.abc import AsyncIterator

import pytest
from sqlmodel import delete
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Subscriber, Topic
from src.use_cases.subscribers.dependencies import (
    list_subscribers_handler,
    subscribe_chat_handler,
    unsubscribe_chat_handler,
)
from src.use_cases.subscribers.list_subscribers import ListSubscribersQuery
from src.use_cases.subscribers.subscribe_chat import SubscribeChatCommand
from src.use_cases.subscribers.unsubscribe_chat import UnsubscribeChatCommand
from src.use_cases.topics.create_topic import CreateTopicCommand
from src.use_cases.topics.dependencies import create_topic_handler


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Subscriber))
        await s.exec(delete(Topic))
        await s.commit()
        yield s


async def test_a_chat_that_says_start_is_listed(session: AsyncSession) -> None:
    await subscribe_chat_handler(session).handle(SubscribeChatCommand(chat_id=10))

    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == [10]


async def test_saying_start_twice_keeps_one_row(session: AsyncSession) -> None:
    handler = subscribe_chat_handler(session)
    await handler.handle(SubscribeChatCommand(chat_id=10))
    await handler.handle(SubscribeChatCommand(chat_id=10))

    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == [10]


async def test_a_group_id_beyond_32_bits_is_stored(session: AsyncSession) -> None:
    await subscribe_chat_handler(session).handle(SubscribeChatCommand(chat_id=-1001234567890))

    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == [
        -1001234567890
    ]


async def test_stop_removes_only_that_chat(session: AsyncSession) -> None:
    subscribe = subscribe_chat_handler(session)
    await subscribe.handle(SubscribeChatCommand(chat_id=10))
    await subscribe.handle(SubscribeChatCommand(chat_id=20))

    await unsubscribe_chat_handler(session).handle(UnsubscribeChatCommand(chat_id=10))

    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == [20]


async def test_stop_from_an_unknown_chat_is_fine(session: AsyncSession) -> None:
    await unsubscribe_chat_handler(session).handle(UnsubscribeChatCommand(chat_id=99))

    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == []


async def test_a_chat_that_said_stop_stays_out_when_the_worker_starts_again(
    session: AsyncSession,
) -> None:
    subscribe = subscribe_chat_handler(session)
    at_start = SubscribeChatCommand(chat_id=10, only_if_new=True)
    await subscribe.handle(at_start)
    await unsubscribe_chat_handler(session).handle(UnsubscribeChatCommand(chat_id=10))

    await subscribe.handle(at_start)
    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == []

    await subscribe.handle(SubscribeChatCommand(chat_id=10))  # /start brings it back
    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == [10]


async def test_a_group_with_topics_is_not_told_the_drops_apart(session: AsyncSession) -> None:
    subscribe = subscribe_chat_handler(session)
    await subscribe.handle(SubscribeChatCommand(chat_id=10))
    await subscribe.handle(SubscribeChatCommand(chat_id=-20))
    await create_topic_handler(session).handle(
        CreateTopicCommand(chat_id=-20, thread_id=1, name="t", min_percent=1, max_percent=99)
    )

    # Its topics already publish those offers: the drops would repeat them in General.
    assert await list_subscribers_handler(session).handle(ListSubscribersQuery()) == [10]
