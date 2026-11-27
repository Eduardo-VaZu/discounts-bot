"""The subscribers use cases against <DB_NAME>_test: who /start and /stop leave in the database."""

from collections.abc import AsyncIterator

import pytest
from sqlmodel import delete
from sqlmodel.ext.asyncio.session import AsyncSession

from src.config import get_engine
from src.persistency.models import Subscriber
from src.use_cases.subscribers.dependencies import (
    list_subscribers_handler,
    subscribe_chat_handler,
    unsubscribe_chat_handler,
)
from src.use_cases.subscribers.list_subscribers import ListSubscribersQuery
from src.use_cases.subscribers.subscribe_chat import SubscribeChatCommand
from src.use_cases.subscribers.unsubscribe_chat import UnsubscribeChatCommand


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with AsyncSession(get_engine(), expire_on_commit=False) as s:
        await s.exec(delete(Subscriber))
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
