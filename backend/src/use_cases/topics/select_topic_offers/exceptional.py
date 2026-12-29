from decimal import Decimal

from src.use_cases.products import percent_off
from src.use_cases.products.sync_products import ScrapedProduct

# Measured on the real catalog (2026-12): about 15 offers a day of all the stores pass both.
MIN_PERCENT = 80
MIN_SAVING = Decimal(50)


def is_exceptional(product: ScrapedProduct) -> bool:
    """Whether the offer cannot wait for the next digest: a price error lasts minutes."""
    return (
        percent_off(product.list_price, product.price) >= MIN_PERCENT
        and product.list_price - product.price >= MIN_SAVING
    )
