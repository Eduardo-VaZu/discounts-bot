"""AddTopicMaxPerHour: the most offers a topic publishes in a rolling hour. Topics from before
get 20.

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "topic", sa.Column("max_per_hour", sa.Integer(), server_default="20", nullable=False)
    )
    op.create_check_constraint("ck_topic_max_per_hour", "topic", "max_per_hour >= 1")


def downgrade() -> None:
    op.drop_constraint("ck_topic_max_per_hour", "topic", type_="check")
    op.drop_column("topic", "max_per_hour")
