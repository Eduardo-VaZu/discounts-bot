import logging
from collections.abc import AsyncIterator, Sequence

from httpx import AsyncClient

from src.scraping.store_scraper import StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

logger = logging.getLogger(__name__)


async def scrape_all(
    scrapers: Sequence[StoreScraper], http: AsyncClient
) -> AsyncIterator[list[ScrapedProduct]]:
    """The batches of every store in turn, never in parallel. A store that fails is logged and
    skipped, so a changed page in one store never stops the others."""
    for scraper in scrapers:
        count = 0
        try:
            async for batch in scraper.scrape(http):
                count += len(batch)
                yield batch
        except Exception:
            logger.exception("scraping %s failed after %d products", scraper.name, count)
            continue
        logger.info("%s: %d products", scraper.name, count)
