"""AddProductCategoryListPrice: the category and the price before the discount of a product.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
import sqlmodel
from alembic import op


revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Added nullable, filled for the rows that exist (no discount known), then made not null.
    op.add_column(
        "product",
        sa.Column("category", sqlmodel.sql.sqltypes.AutoString(length=300), nullable=True),
    )
    op.add_column(
        "product", sa.Column("list_price", sa.Numeric(precision=12, scale=2), nullable=True)
    )
    op.execute("UPDATE product SET category = '', list_price = price")
    op.alter_column("product", "category", nullable=False)
    op.alter_column("product", "list_price", nullable=False)


def downgrade() -> None:
    op.drop_column("product", "list_price")
    op.drop_column("product", "category")
