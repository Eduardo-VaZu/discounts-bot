from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.subscribers.unsubscribe_chat.unsubscribe_chat_command import (
    UnsubscribeChatCommand,
)


class UnsubscribeChatHandler(Handler[UnsubscribeChatCommand, None]):
    """Stops sending the price changes to a chat, until it says /start."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: UnsubscribeChatCommand) -> None:
        async def work(repositories: Repositories) -> None:
            await repositories.subscribers.set_stopped(message.chat_id, stopped=True)

        await self._unit_of_work.execute(work)
