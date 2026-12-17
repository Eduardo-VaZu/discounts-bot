"""Builds this group's handlers from the ports, given a session."""

from sqlmodel.ext.asyncio.session import AsyncSession

from src.persistency.dependencies import topic_repository, unit_of_work
from src.use_cases.topics.backfill_topic import BackfillTopicHandler
from src.use_cases.topics.create_topic import CreateTopicHandler
from src.use_cases.topics.delete_topic import DeleteTopicHandler
from src.use_cases.topics.end_offers import EndOffersHandler
from src.use_cases.topics.list_open_offers import ListOpenOffersHandler
from src.use_cases.topics.list_topics import ListTopicsHandler
from src.use_cases.topics.mark_offers_ended import MarkOffersEndedHandler
from src.use_cases.topics.mark_offers_published import MarkOffersPublishedHandler
from src.use_cases.topics.record_misses import RecordMissesHandler
from src.use_cases.topics.report_topics import ReportTopicsHandler
from src.use_cases.topics.select_topic_offers import SelectTopicOffersHandler
from src.use_cases.topics.update_topic import UpdateTopicHandler


def create_topic_handler(session: AsyncSession) -> CreateTopicHandler:
    return CreateTopicHandler(unit_of_work(session))


def update_topic_handler(session: AsyncSession) -> UpdateTopicHandler:
    return UpdateTopicHandler(unit_of_work(session))


def delete_topic_handler(session: AsyncSession) -> DeleteTopicHandler:
    return DeleteTopicHandler(unit_of_work(session))


def list_topics_handler(session: AsyncSession) -> ListTopicsHandler:
    return ListTopicsHandler(topic_repository(session))


def backfill_topic_handler(session: AsyncSession) -> BackfillTopicHandler:
    return BackfillTopicHandler(unit_of_work(session))


def select_topic_offers_handler(session: AsyncSession) -> SelectTopicOffersHandler:
    return SelectTopicOffersHandler(unit_of_work(session))


def mark_offers_published_handler(session: AsyncSession) -> MarkOffersPublishedHandler:
    return MarkOffersPublishedHandler(unit_of_work(session))


def mark_offers_ended_handler(session: AsyncSession) -> MarkOffersEndedHandler:
    return MarkOffersEndedHandler(unit_of_work(session))


def record_misses_handler(session: AsyncSession) -> RecordMissesHandler:
    return RecordMissesHandler(unit_of_work(session))


def end_offers_handler(session: AsyncSession) -> EndOffersHandler:
    return EndOffersHandler(unit_of_work(session))


def report_topics_handler(session: AsyncSession) -> ReportTopicsHandler:
    return ReportTopicsHandler(unit_of_work(session))


def list_open_offers_handler(session: AsyncSession) -> ListOpenOffersHandler:
    return ListOpenOffersHandler(unit_of_work(session))
