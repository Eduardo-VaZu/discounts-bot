from datetime import UTC, datetime
from itertools import batched

from src.persistency.models import Product
from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.products.product_mapper import to_product_contract
from src.use_cases.products.sync_products.sync_products_command import SyncProductsCommand
from src.use_cases.products.sync_products.sync_products_contract import PriceChange
from src.use_cases.shared import Handler

# Skus per query: far under the driver's limit of bound parameters.
LOOKUP_CHUNK = 1000


class SyncProductsHandler(Handler[SyncProductsCommand, list[PriceChange]]):
    """Saves what the stores show now; returns the products whose price moved."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: SyncProductsCommand) -> list[PriceChange]:
        async def work(repositories: Repositories) -> list[PriceChange]:
            now = datetime.now(UTC)
            changes: list[PriceChange] = []
            to_save: list[Product] = []
            # One query per chunk of skus, not one per product: a department has thousands.
            saved: dict[tuple[str, str], Product] = {}
            for store in {p.store for p in message.products}:
                skus = [p.sku for p in message.products if p.store == store]
                for chunk in batched(skus, LOOKUP_CHUNK, strict=False):
                    for found in await repositories.products.find_by_store_and_skus(store, chunk):
                        saved[(found.store, found.sku)] = found
            for scraped in message.products:
                product = saved.get((scraped.store, scraped.sku))
                if product is None:
                    created = Product(
                        **scraped.model_dump(), lowest_price=scraped.price, updated_at=now
                    )
                    saved[(scraped.store, scraped.sku)] = created
                    to_save.append(created)
                    continue
                old_price = product.price
                # A row from before the column knows only its last price.
                lowest = old_price if product.lowest_price is None else product.lowest_price
                product.lowest_price = min(lowest, scraped.price)
                product.name, product.url, product.price = scraped.name, scraped.url, scraped.price
                product.category, product.list_price = scraped.category, scraped.list_price
                product.image_url, product.cart_url = scraped.image_url, scraped.cart_url
                product.updated_at = now
                to_save.append(product)
                if old_price != scraped.price:
                    record_low = scraped.price < lowest
                    contract = to_product_contract(product).model_copy(
                        update={"record_low": record_low}
                    )
                    changes.append(
                        PriceChange(
                            product=contract,
                            old_price=old_price,
                            sku=product.sku,
                            record_low=record_low,
                        )
                    )
            # One flush for the whole batch, not one round trip per product.
            await repositories.products.save_all(to_save)
            return changes

        return await self._unit_of_work.execute(work)
