from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.shared import Handler
from src.use_cases.topics.report_topics.report_topics_contract import TopicReport
from src.use_cases.topics.report_topics.report_topics_query import ReportTopicsQuery

# The offers the report lists; the count above them covers all.
BEST_SHOWN = 5


class ReportTopicsHandler(Handler[ReportTopicsQuery, list[TopicReport]]):
    """A report for each active topic that published something in the window; a topic that
    published nothing has none. A read: it records nothing."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: ReportTopicsQuery) -> list[TopicReport]:
        async def work(repositories: Repositories) -> list[TopicReport]:
            reports: list[TopicReport] = []
            for topic in await repositories.topics.find_enabled():
                offers = await repositories.sent_offers.find_since(topic.id, message.window)
                if not offers:
                    continue
                # A row with no percent (published before it was kept) ranks last.
                ranked = sorted(offers, key=lambda o: -1 if o.percent is None else o.percent)
                reports.append(
                    TopicReport(
                        chat_id=topic.chat_id,
                        thread_id=topic.thread_id,
                        published=len(offers),
                        ended=sum(1 for o in offers if o.ended),
                        best=[o.block for o in reversed(ranked) if o.block][:BEST_SHOWN],
                    )
                )
            return reports

        return await self._unit_of_work.execute(work)
