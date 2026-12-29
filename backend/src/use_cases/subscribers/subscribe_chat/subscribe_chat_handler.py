from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.subscribers.subscribe_chat.subscribe_chat_command import SubscribeChatCommand


class SubscribeChatHandler(Handler[SubscribeChatCommand, None]):
    """Starts sending the price changes to a chat. Saying /start again changes nothing."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: SubscribeChatCommand) -> None:
        async def work(repositories: Repositories) -> None:
            if message.only_if_new:
                await repositories.subscribers.add_if_missing(message.chat_id)
            else:
                await repositories.subscribers.set_stopped(message.chat_id, stopped=False)

        await self._unit_of_work.execute(work)
