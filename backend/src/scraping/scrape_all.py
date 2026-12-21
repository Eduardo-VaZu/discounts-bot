import logging
import time
from collections.abc import AsyncGenerator, Mapping, Sequence

from httpx import AsyncClient

from src.scraping.merge import merge
from src.scraping.store_scraper import Reread, StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

logger = logging.getLogger(__name__)

# Batches read ahead while the round saves and sends an earlier one. A restart loses these too,
# and the next round reads them again.
BATCHES_AHEAD = 3


def scrape_all(
    scrapers: Sequence[StoreScraper], http: AsyncClient
) -> AsyncGenerator[list[ScrapedProduct]]:
    """The batches of every store, the stores read at the same time and each one a request at a
    time. A store that fails is logged and skipped, so a changed page in one store never stops
    the others."""
    return merge([_scrape_one(scraper, http) for scraper in scrapers], BATCHES_AHEAD)


async def _scrape_one(
    scraper: StoreScraper, http: AsyncClient
) -> AsyncGenerator[list[ScrapedProduct]]:
    count = 0
    started = time.monotonic()
    try:
        async for batch in scraper.scrape(http):
            count += len(batch)
            yield batch
    except Exception:
        logger.exception("scraping %s failed after %d products", scraper.name, count)
        return
    logger.info("%s: %d products read in %.0f s", scraper.name, count, time.monotonic() - started)


def scrape_products_all(
    scrapers: Sequence[StoreScraper], http: AsyncClient, skus_by_store: Mapping[str, Sequence[str]]
) -> AsyncGenerator[Reread]:
    """The given products of each store that has any, with the same concurrency and isolation as
    `scrape_all`."""
    return merge(
        [
            _reread_one(scraper, http, skus)
            for scraper in scrapers
            if (skus := skus_by_store.get(scraper.name))
        ],
        BATCHES_AHEAD,
    )


async def _reread_one(
    scraper: StoreScraper, http: AsyncClient, skus: Sequence[str]
) -> AsyncGenerator[Reread]:
    count = 0
    try:
        async for reread in scraper.scrape_products(http, skus):
            count += len(reread.found)
            yield reread
    except Exception:
        logger.exception("re-reading %s failed after %d products", scraper.name, count)
        return
    logger.info("%s: %d of %d open products re-read", scraper.name, count, len(skus))
