from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.subscribers.unsubscribe_chat.unsubscribe_chat_command import (
    UnsubscribeChatCommand,
)


class UnsubscribeChatHandler(Handler[UnsubscribeChatCommand, None]):
    """Stops sending the price changes to a chat. A chat that was never saved is not an error."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: UnsubscribeChatCommand) -> None:
        async def work(repositories: Repositories) -> None:
            await repositories.subscribers.remove(message.chat_id)

        await self._unit_of_work.execute(work)
