"""AddSubscriberStoppedAndSentOfferHeading: a chat that said /stop keeps its row, so a restart does
not subscribe it again; an offer published in a digest keeps the title of its message. Rows from
before are subscribed and went out alone.

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sentoffer", sa.Column("heading", sa.Text(), nullable=True))
    op.add_column(
        "subscriber", sa.Column("stopped", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("subscriber", "stopped")
    op.drop_column("sentoffer", "heading")
