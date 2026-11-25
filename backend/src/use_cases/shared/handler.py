from abc import ABC, abstractmethod


class Handler[TMessage, TResult](ABC):
    @abstractmethod
    async def handle(self, message: TMessage) -> TResult: ...
