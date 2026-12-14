from uuid import UUID, uuid4

from sqlalchemy import ARRAY, BigInteger, CheckConstraint, String, UniqueConstraint
from sqlmodel import Field, SQLModel


class Topic(SQLModel, table=True):
    """A topic of a Telegram forum group and what it shows: the offers whose discount falls in
    its range and whose category holds one of its words (any category when it has none)."""

    __table_args__ = (
        UniqueConstraint("chat_id", "thread_id", name="uq_topic_chat_thread"),
        CheckConstraint(
            "min_percent >= 1 AND max_percent <= 99 AND min_percent <= max_percent",
            name="ck_topic_percent_range",
        ),
        CheckConstraint("max_per_hour >= 1", name="ck_topic_max_per_hour"),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    # Group ids pass 32 bits, so a plain integer column is not enough.
    chat_id: int = Field(sa_type=BigInteger)
    thread_id: int = Field(sa_type=BigInteger)
    name: str = Field(max_length=128)
    min_percent: int
    max_percent: int
    categories: list[str] = Field(default_factory=list, sa_type=ARRAY(String))
    enabled: bool = True
    # The most offers the topic publishes in a rolling hour; the rest wait for a later hour.
    max_per_hour: int = Field(default=20, sa_column_kwargs={"server_default": "20"})
