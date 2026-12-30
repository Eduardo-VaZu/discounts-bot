from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.products.sync_products import ScrapedProduct
from src.use_cases.shared import Handler
from src.use_cases.topics.backfill_topic.backfill_topic_command import BackfillTopicCommand
from src.use_cases.topics.select_topic_offers import TopicOffers, select_for_topic

# A shortlist of the biggest discounts, enough to find the next few offers a topic lacks.
BACKFILL_CANDIDATES = 500


class BackfillTopicHandler(Handler[BackfillTopicCommand, TopicOffers | None]):
    """What a topic gets now from the offers already saved, instead of waiting for the scraping
    round to read them again; None when it is paused, unknown or has nothing new. Like a round,
    it gives a few offers at a time."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: BackfillTopicCommand) -> TopicOffers | None:
        async def work(repositories: Repositories) -> TopicOffers | None:
            topic = await repositories.topics.find_by_chat_and_thread(
                message.chat_id, message.thread_id
            )
            if topic is None or not topic.enabled:
                return None
            saved = await repositories.products.find_discounted_between(
                topic.min_percent,
                topic.max_percent,
                topic.categories,
                BACKFILL_CANDIDATES,
                above_price=topic.above_price,
                max_price=topic.max_price,
            )
            products = [ScrapedProduct.model_validate(p, from_attributes=True) for p in saved]
            return await select_for_topic(repositories, topic, products)

        return await self._unit_of_work.execute(work)
