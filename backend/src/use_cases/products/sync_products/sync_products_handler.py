from datetime import UTC, datetime

from src.persistency.models import Product
from src.persistency.transactions import Repositories, UnitOfWork
from src.use_cases.products.product_mapper import to_product_contract
from src.use_cases.products.sync_products.sync_products_command import SyncProductsCommand
from src.use_cases.products.sync_products.sync_products_contract import PriceChange
from src.use_cases.shared import Handler


class SyncProductsHandler(Handler[SyncProductsCommand, list[PriceChange]]):
    """Saves what the stores show now; returns the products whose price moved."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        self._unit_of_work = unit_of_work

    async def handle(self, message: SyncProductsCommand) -> list[PriceChange]:
        async def work(repositories: Repositories) -> list[PriceChange]:
            now = datetime.now(UTC)
            changes: list[PriceChange] = []
            for scraped in message.products:
                product = await repositories.products.find_by_store_and_sku(
                    scraped.store, scraped.sku
                )
                if product is None:
                    await repositories.products.save(
                        Product(**scraped.model_dump(), updated_at=now)
                    )
                    continue
                old_price = product.price
                product.name, product.url, product.price = scraped.name, scraped.url, scraped.price
                product.category, product.list_price = scraped.category, scraped.list_price
                product.image_url = scraped.image_url
                product.updated_at = now
                await repositories.products.save(product)
                if old_price != scraped.price:
                    changes.append(
                        PriceChange(product=to_product_contract(product), old_price=old_price)
                    )
            return changes

        return await self._unit_of_work.execute(work)
