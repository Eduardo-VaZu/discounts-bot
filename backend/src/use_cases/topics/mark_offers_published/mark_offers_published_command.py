from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from src.use_cases.topics.select_topic_offers import OfferPrice


@dataclass(frozen=True)
class MarkOffersPublishedCommand:
    topic_id: UUID
    prices: Sequence[OfferPrice]
