from abc import ABC, abstractmethod


class DatabaseCheck(ABC):
    """Does the database answer? Read by the health route."""

    @abstractmethod
    async def is_up(self) -> bool: ...
