from uuid import UUID

from pydantic import BaseModel, Field


class EndedBlock(BaseModel):
    """One offer of a published message, as it was sent."""

    text: str
    ended: bool


class EndedMessage(BaseModel):
    """A published message with an offer that ended: what it says now, block by block."""

    chat_id: int
    message_id: int
    blocks: list[EndedBlock]
    # The offers of this message that end now: they are flagged once the edit succeeds.
    offer_ids: list[UUID] = Field(default_factory=list[UUID])
