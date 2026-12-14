from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import DateTime, UniqueConstraint
from sqlmodel import Field, SQLModel


class Product(SQLModel, table=True):
    """The last price seen for one product of one store."""

    __table_args__ = (UniqueConstraint("store", "sku", name="uq_product_store_sku"),)

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    store: str = Field(max_length=50)
    sku: str = Field(max_length=100)
    name: str = Field(max_length=500)
    url: str = Field(max_length=2000)
    category: str = Field(max_length=300)
    price: Decimal = Field(max_digits=12, decimal_places=2)
    list_price: Decimal = Field(max_digits=12, decimal_places=2)
    image_url: str | None = Field(default=None, max_length=2000)
    cart_url: str | None = Field(default=None, max_length=2000)
    # The lowest price any round has seen; null on a row saved before this column existed.
    lowest_price: Decimal | None = Field(default=None, max_digits=12, decimal_places=2)
    updated_at: datetime = Field(sa_type=DateTime(timezone=True))
