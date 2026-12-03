from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class SentOffer(SQLModel, table=True):
    """The lowest price of a product already published in a topic: it is how a topic never
    repeats an offer. Deleting the topic deletes its rows."""

    __table_args__ = (
        UniqueConstraint("topic_id", "store", "sku", name="uq_sent_offer_topic_store_sku"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    topic_id: UUID = Field(foreign_key="topic.id", ondelete="CASCADE")
    store: str = Field(max_length=50)
    sku: str = Field(max_length=100)
    price: Decimal = Field(max_digits=12, decimal_places=2)
