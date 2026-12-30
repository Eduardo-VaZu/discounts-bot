"""AddTopicPriceRange: the prices a topic takes, over `above_price` and up to `max_price`. Topics
from before take any price.

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "topic",
        sa.Column(
            "above_price", sa.Numeric(precision=12, scale=2), server_default="0", nullable=False
        ),
    )
    op.add_column("topic", sa.Column("max_price", sa.Numeric(precision=12, scale=2), nullable=True))
    op.create_check_constraint(
        "ck_topic_price_range",
        "topic",
        "above_price >= 0 AND (max_price IS NULL OR max_price > above_price)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_topic_price_range", "topic", type_="check")
    op.drop_column("topic", "max_price")
    op.drop_column("topic", "above_price")
