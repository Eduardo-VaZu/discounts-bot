from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable

from src.persistency.transactions.repositories import Repositories


class UnitOfWork(ABC):
    @abstractmethod
    async def execute[T](self, work: Callable[[Repositories], Awaitable[T]]) -> T: ...
