from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.record_misses.record_misses_command import RecordMissesCommand


class RecordMissesHandler(Handler[RecordMissesCommand, None]):
    """Counts what a round's re-read found: a product read again starts its offers' count over,
    one the store no longer sells adds a miss, and at MISSES_BEFORE_END its offers end."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: RecordMissesCommand) -> None:
        async def work(repositories: Repositories) -> None:
            await repositories.sent_offers.record_misses(message.seen, message.gone)

        await self._unit_of_work.execute(work)
