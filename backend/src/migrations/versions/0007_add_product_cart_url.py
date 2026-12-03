"""AddProductCartUrl: the link that puts a product in the buyer's cart, null until a round
saves it.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "product",
        sa.Column("cart_url", sqlmodel.sql.sqltypes.AutoString(length=2000), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("product", "cart_url")
