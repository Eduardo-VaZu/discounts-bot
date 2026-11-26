from pydantic import BaseModel


class CategoryContract(BaseModel):
    """A department of a store and how many of its products are on discount now."""

    name: str
    offers: int
