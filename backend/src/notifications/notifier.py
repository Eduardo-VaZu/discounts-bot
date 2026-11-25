from abc import ABC, abstractmethod


class Notifier(ABC):
    """Tells the people who follow the stores what changed."""

    @abstractmethod
    async def notify(self, text: str) -> None: ...
