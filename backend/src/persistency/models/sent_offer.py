from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, Text, UniqueConstraint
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
    # Where the offer was published and what it said, to edit the message when the offer ends.
    # Null on a row saved before the topic kept them.
    message_id: int | None = Field(default=None, sa_type=BigInteger)
    # Its place among the offers of one message.
    position: int = Field(default=0, sa_column_kwargs={"server_default": "0"})
    block: str | None = Field(default=None, sa_type=Text)
    # The title of the digest it went in, to write the message again; null when it went alone, as
    # every offer does now.
    heading: str | None = Field(default=None, sa_type=Text)
    ended: bool = Field(default=False, sa_column_kwargs={"server_default": "false"})
    # Re-reads in a row that did not find the product buyable; the offer ends at 3.
    misses: int = Field(default=0, sa_column_kwargs={"server_default": "0"})
    # The discount the offer had when it was published, for the hourly report. Null on a row saved
    # before the topic kept it.
    percent: int | None = None
    # When the offer was published, by the database clock. Null on a row saved before the column.
    sent_at: datetime | None = Field(default=None, sa_type=DateTime(timezone=True))
