import asyncio
from collections.abc import AsyncGenerator, Sequence


class _End:
    def __init__(self, error: Exception | None) -> None:
        self.error = error


async def merge[T](sources: Sequence[AsyncGenerator[T]], size: int) -> AsyncGenerator[T]:
    """The items of every source, as they come: each source is read at its own pace, and goes on
    reading while the consumer works on an earlier item. At most `size` items wait, so a slow
    consumer holds the sources back instead of filling the memory. A source that fails ends the
    merge with its error, and the others are closed."""
    queue: asyncio.Queue[T | _End] = asyncio.Queue(size)

    async def fill(source: AsyncGenerator[T]) -> None:
        error: Exception | None = None
        try:
            async for item in source:
                await queue.put(item)
        except Exception as e:
            error = e
        finally:
            await source.aclose()  # also when the consumer left and this task is cancelled
        await queue.put(_End(error))

    producers = [asyncio.create_task(fill(source)) for source in sources]
    running = len(producers)
    try:
        while running:
            item = await queue.get()
            if not isinstance(item, _End):
                yield item
                continue
            running -= 1
            if item.error is not None:
                raise item.error
    finally:
        for producer in producers:
            producer.cancel()
        await asyncio.gather(*producers, return_exceptions=True)
