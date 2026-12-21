import asyncio
from collections.abc import AsyncGenerator

import pytest

from src.scraping.merge import merge


async def numbers(count: int, produced: list[int]) -> AsyncGenerator[int]:
    for n in range(count):
        produced.append(n)
        yield n


async def test_yields_everything_in_order() -> None:
    assert [n async for n in merge([numbers(5, [])], 2)] == [0, 1, 2, 3, 4]


async def test_source_goes_on_reading_while_the_consumer_is_busy() -> None:
    produced: list[int] = []
    async for n in merge([numbers(10, produced)], 3):
        if n == 0:
            for _ in range(10):  # the consumer is busy: the event loop runs the source
                await asyncio.sleep(0)
            # One taken, three waiting in the queue and one in the source's hand.
            assert len(produced) == 5
            return


async def test_source_error_comes_after_what_was_read() -> None:
    async def failing() -> AsyncGenerator[int]:
        yield 1
        raise RuntimeError("store down")

    seen: list[int] = []
    with pytest.raises(RuntimeError, match="store down"):
        async for n in merge([failing()], 2):
            seen.append(n)
    assert seen == [1]


async def test_consumer_that_stops_stops_the_source() -> None:
    closed = asyncio.Event()

    async def endless() -> AsyncGenerator[int]:
        try:
            n = 0
            while True:
                yield n
                n += 1
        finally:
            closed.set()

    stream = merge([endless()], 2)
    assert await anext(stream) == 0
    await stream.aclose()
    await asyncio.wait_for(closed.wait(), timeout=1)


async def test_sources_are_read_at_the_same_time() -> None:
    """The first source can only end once the second one has gone: read in turn, it would hang."""
    second_went = asyncio.Event()

    async def first() -> AsyncGenerator[str]:
        await second_went.wait()
        yield "first"

    async def second() -> AsyncGenerator[str]:
        second_went.set()
        yield "second"

    async def read() -> list[str]:
        return [item async for item in merge([first(), second()], 2)]

    assert await asyncio.wait_for(read(), timeout=1) == ["second", "first"]


async def test_a_failing_source_stops_the_others() -> None:
    closed = asyncio.Event()

    async def endless() -> AsyncGenerator[int]:
        try:
            while True:
                yield 0
                await asyncio.sleep(0)
        finally:
            closed.set()

    async def failing() -> AsyncGenerator[int]:
        await asyncio.sleep(0.01)
        raise RuntimeError("store down")
        yield 1

    with pytest.raises(RuntimeError, match="store down"):
        async for _ in merge([endless(), failing()], 2):
            pass
    await asyncio.wait_for(closed.wait(), timeout=1)


async def test_no_source_yields_nothing() -> None:
    none: list[AsyncGenerator[int]] = []
    assert [item async for item in merge(none, 2)] == []
