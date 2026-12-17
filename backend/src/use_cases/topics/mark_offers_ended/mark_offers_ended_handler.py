from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.mark_offers_ended.mark_offers_ended_command import MarkOffersEndedCommand


class MarkOffersEndedHandler(Handler[MarkOffersEndedCommand, None]):
    """Flags offers as ended once Telegram accepted the edit of their message, so they are not
    ended twice."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: MarkOffersEndedCommand) -> None:
        async def work(repositories: Repositories) -> None:
            await repositories.sent_offers.mark_ended(message.ids)

        await self._unit_of_work.execute(work)
