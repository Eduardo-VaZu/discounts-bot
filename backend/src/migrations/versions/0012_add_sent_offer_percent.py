"""AddSentOfferPercent: the discount an offer had when a topic published it, to rank the best of
the hour in the hourly report. Rows from before have none and rank last.

Revision ID: 0012
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sentoffer", sa.Column("percent", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("sentoffer", "percent")
