"""Real Plaza: the mall chain lists fixed-price promotions (a combo at S/ 12.90) per mall. Each
promotion is a product: its price is the badge and its regular price is the one its description
gives ("Precio regular: S/20.90"), so the discount is real and the usual topics publish it. The
page is server-rendered Next.js, so plain HTTP is enough: no browser."""

import asyncio
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import UTC, datetime
from decimal import Decimal

from httpx import AsyncClient
from pydantic import BaseModel, Field

from src.scraping.store_scraper import Reread, StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

# The Next.js data of a page comes as strings pushed into the document: they join into JSON.
FLIGHT_CHUNK = re.compile(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)')
PROMOTION_START = '{"id":"promotion-mall-'
PRICE = re.compile(r"S/\s*(\d+(?:[.,]\d+)?)")
REGULAR_PRICE = re.compile(r"precio\s+regular\W*S/\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE)
PAUSE_SECONDS = 1.0


class _Tenant(BaseModel):
    label: str


class _Promotion(BaseModel):
    promotion_id: int = Field(alias="promotionMallId")
    slug: str
    price_badge: str = Field(alias="priceBadge")
    description: str | None = None
    image_url: str | None = Field(default=None, alias="cardImage")
    category: str | None = Field(default=None, alias="categoryName")
    starts_at: datetime = Field(alias="dateOperationStart")
    ends_at: datetime = Field(alias="dateOperationEnd")
    tenant: _Tenant


def _amount(text: str) -> Decimal:
    return Decimal(text.replace(",", "."))


def _promotions(html: str) -> list[_Promotion]:
    chunks = FLIGHT_CHUNK.findall(html)
    if not chunks:
        raise ValueError("no Next.js data in the page: Real Plaza changed it")
    data = "".join(str(json.loads(chunk)) for chunk in chunks)
    decoder = json.JSONDecoder()
    found: list[_Promotion] = []
    at = data.find(PROMOTION_START)
    while at >= 0:
        raw, length = decoder.raw_decode(data[at:])
        found.append(_Promotion.model_validate(raw))
        at = data.find(PROMOTION_START, at + length)
    return found


def _product(store: str, base_url: str, promotion: _Promotion) -> ScrapedProduct | None:
    """None when the promotion is not on now or its badge has no price (a "2x1")."""
    now = datetime.now(UTC)
    badge = PRICE.search(promotion.price_badge)
    if badge is None or not promotion.starts_at <= now <= promotion.ends_at:
        return None
    description = promotion.description or ""
    regular = REGULAR_PRICE.search(description)
    price = _amount(badge.group(1))
    # A regular price at or under the promotion's is no discount: keep the contract's "equal".
    list_price = max(price, _amount(regular.group(1))) if regular else price
    what = " ".join(REGULAR_PRICE.split(description)[0].split()) if regular else ""
    what = what or " ".join(description.split())
    name = f"{promotion.tenant.label} - {what}" if what else promotion.tenant.label
    return ScrapedProduct(
        store=store,
        sku=str(promotion.promotion_id),
        name=name[:500],
        url=f"{base_url}/{promotion.slug}",
        category=promotion.category or "Promociones",
        price=price,
        list_price=list_price,
        image_url=promotion.image_url,
    )


class RealPlazaScraper(StoreScraper):
    def __init__(
        self,
        base_url: str,
        malls: Sequence[str],
        interval_minutes: int | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._base_url = base_url
        self._malls = malls
        self._interval_minutes = interval_minutes
        self._sleep = sleep

    @property
    def name(self) -> str:
        return "realplaza"

    @property
    def interval_minutes(self) -> int | None:
        return self._interval_minutes

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        seen: set[str] = set()
        for index, mall in enumerate(self._malls):
            if index:
                await self._sleep(PAUSE_SECONDS)  # one request at a time, never in a burst
            response = await http.get(f"{self._base_url}/{mall}/promociones")
            response.raise_for_status()  # a failing mall gives the store up for this round
            batch: list[ScrapedProduct] = []
            for promotion in _promotions(response.text):
                product = _product(self.name, self._base_url, promotion)
                if product is not None and product.sku not in seen:
                    seen.add(product.sku)
                    batch.append(product)
            if batch:
                yield batch

    async def scrape_products(
        self, http: AsyncClient, skus: Sequence[str]
    ) -> AsyncIterator[Reread]:
        # A promotion has no page of its own to ask for: read every mall and pick the asked ones.
        asked = set(skus)
        found = [p async for batch in self.scrape(http) for p in batch if p.sku in asked]
        read = {p.sku for p in found}
        yield Reread(store=self.name, found=found, gone=[s for s in skus if s not in read])
