from uuid import UUID, uuid4

from sqlalchemy import BigInteger, UniqueConstraint
from sqlmodel import Field, SQLModel


class Subscriber(SQLModel, table=True):
    """A Telegram chat that gets the price changes: it said /start and has not said /stop."""

    __table_args__ = (UniqueConstraint("chat_id", name="uq_subscriber_chat_id"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    # Group ids pass 32 bits, so a plain integer column is not enough.
    chat_id: int = Field(sa_type=BigInteger)
