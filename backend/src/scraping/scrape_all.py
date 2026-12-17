import logging
import time
from collections.abc import AsyncIterator, Mapping, Sequence

from httpx import AsyncClient

from src.scraping.store_scraper import Reread, StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

logger = logging.getLogger(__name__)


async def scrape_all(
    scrapers: Sequence[StoreScraper], http: AsyncClient
) -> AsyncIterator[list[ScrapedProduct]]:
    """The batches of every store in turn, never in parallel. A store that fails is logged and
    skipped, so a changed page in one store never stops the others."""
    for scraper in scrapers:
        count = 0
        started = time.monotonic()
        try:
            async for batch in scraper.scrape(http):
                count += len(batch)
                yield batch
        except Exception:
            logger.exception("scraping %s failed after %d products", scraper.name, count)
            continue
        logger.info(
            "%s: %d products read in %.0f s", scraper.name, count, time.monotonic() - started
        )


async def scrape_products_all(
    scrapers: Sequence[StoreScraper], http: AsyncClient, skus_by_store: Mapping[str, Sequence[str]]
) -> AsyncIterator[Reread]:
    """The given products of each store that has any, one store at a time, with the same
    isolation as `scrape_all`: a store that fails is logged and the others go on."""
    for scraper in scrapers:
        skus = skus_by_store.get(scraper.name)
        if not skus:
            continue
        count = 0
        try:
            async for reread in scraper.scrape_products(http, skus):
                count += len(reread.found)
                yield reread
        except Exception:
            logger.exception("re-reading %s failed after %d products", scraper.name, count)
            continue
        logger.info("%s: %d of %d open products re-read", scraper.name, count, len(skus))
