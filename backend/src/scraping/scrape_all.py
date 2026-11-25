import logging
from collections.abc import Sequence

from httpx import AsyncClient

from src.scraping.store_scraper import StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

logger = logging.getLogger(__name__)


async def scrape_all(scrapers: Sequence[StoreScraper], http: AsyncClient) -> list[ScrapedProduct]:
    """Every store in turn, never in parallel. A store that fails is logged and skipped, so a
    changed page in one store never stops the others."""
    products: list[ScrapedProduct] = []
    for scraper in scrapers:
        try:
            found = await scraper.scrape(http)
        except Exception:
            logger.exception("scraping %s failed", scraper.name)
            continue
        logger.info("%s: %d products", scraper.name, len(found))
        products.extend(found)
    return products
