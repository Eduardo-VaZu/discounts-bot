from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from src.use_cases.products.product_contract import ProductContract


class ScrapedProduct(BaseModel):
    """One product as a store shows it now: what every scraper returns. Validated here, so a
    store's bad data fails in its own scraper and never reaches the database."""

    model_config = ConfigDict(frozen=True)

    store: str = Field(min_length=1, max_length=50)
    sku: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=1, max_length=2000)
    category: str = Field(min_length=1, max_length=300)
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    # The price before the discount: equal to price when there is none.
    list_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    image_url: str | None = Field(default=None, max_length=2000)
    # A link that puts the product in the buyer's cart, when the store has one.
    cart_url: str | None = Field(default=None, max_length=2000)


class PriceChange(BaseModel):
    product: ProductContract
    old_price: Decimal
    # Which product the change is of, to find it again in a batch.
    sku: str = ""
    record_low: bool = False
