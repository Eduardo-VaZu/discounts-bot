"""Every model is imported here: Alembic reads this metadata, and a model it never imports
does not exist for autogenerate (the migration comes out empty)."""

from sqlmodel import SQLModel

from src.persistency.models.product import Product
from src.persistency.models.subscriber import Subscriber

metadata = SQLModel.metadata

__all__ = ["Product", "Subscriber", "metadata"]
