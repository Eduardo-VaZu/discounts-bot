"""AddSentOfferMessage: where a topic published an offer and what it said, to edit the message
when the offer ends. Rows from before have no message, so they never end.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sentoffer", sa.Column("message_id", sa.BigInteger(), nullable=True))
    op.add_column(
        "sentoffer", sa.Column("position", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column("sentoffer", sa.Column("block", sa.Text(), nullable=True))
    op.add_column(
        "sentoffer", sa.Column("ended", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("sentoffer", "ended")
    op.drop_column("sentoffer", "block")
    op.drop_column("sentoffer", "position")
    op.drop_column("sentoffer", "message_id")
