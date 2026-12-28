"""A store on the Falabella platform (Tottus): every page carries its data as JSON inside the
HTML (Next.js), so plain HTTP is enough: no browser. The site's contract is described in
_bmad-output/specs/spec-tottus-scraper/tottus-site.md."""

import asyncio
import logging
import math
import re
from bisect import bisect_right
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from decimal import Decimal

from httpx import AsyncClient, HTTPError, HTTPStatusError, Response
from pydantic import BaseModel, Field

from src.scraping.polite_get import FAILURES_BEFORE_GIVING_UP, StoreUnavailable, polite_get
from src.scraping.store_scraper import Reread, StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

logger = logging.getLogger(__name__)

NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.DOTALL)
CATEGORY_ID = re.compile(r"/lista/([^/]+)")
# What a buyer without the store's card pays, first match. `cmrPrice` is the card's: never read.
CURRENT_PRICES = ("eventPrice", "internetPrice", "normalPrice")
# In the default order ("recommended") the pages of a department repeat products and never show
# others: a quarter of Abarrotes (checked live). By price it is about a tenth.
WALK_ORDER = "derived.currentPrice,asc"


class _Price(BaseModel):
    type: str
    price: list[str]


class _Item(BaseModel):
    product_id: str = Field(alias="productId")
    sku_id: str = Field(alias="skuId")
    name: str = Field(alias="displayName")
    url: str
    images: list[str] = Field(default_factory=list[str], alias="mediaUrls")
    prices: list[_Price]


class _Pagination(BaseModel):
    count: int
    per_page: int = Field(alias="perPage", gt=0)


class _Crumb(BaseModel):
    label: str


class _Listing(BaseModel):
    results: list[object]
    pagination: _Pagination
    crumbs: list[_Crumb] = Field(alias="breadCrumbData", min_length=1)


class _Link(BaseModel):
    href: str


class _Entry(BaseModel):
    item_url: str | _Link | None = None


class _Menu(BaseModel):
    categories: list[_Entry] = Field(min_length=1)


class _NavigationMenu(BaseModel):
    entry: _Menu


class _Header(BaseModel):
    menu: _NavigationMenu = Field(alias="sisNavigationMenu")


class _ServerData(BaseModel):
    header: _Header = Field(alias="headerData")


class _Home(BaseModel):
    data: _ServerData = Field(alias="serverData")


class _Media(BaseModel):
    url: str


class _Variant(BaseModel):
    id: str
    # A sold out variant comes without the flag.
    buyable: bool = Field(default=False, alias="isPurchaseable")
    prices: list[_Price]
    images: list[_Media] = Field(default_factory=list[_Media], alias="medias")


class _Product(BaseModel):
    id: str
    name: str
    slug: str
    out_of_stock: bool = Field(alias="isOutOfStock")
    variants: list[_Variant]
    crumbs: list[_Crumb] = Field(alias="breadCrumb", min_length=1)


class _ProductData(BaseModel):
    product: _Product = Field(alias="productData")


class _Props[T](BaseModel):
    page: T = Field(alias="pageProps")


class _Page[T](BaseModel):
    props: _Props[T]


def _page_props[T: BaseModel](html: str, model: type[T]) -> T:
    """Raises `ValueError` for a page with no data or not of this kind (a redirect, a block)."""
    found = NEXT_DATA.search(html)
    if found is None:
        raise ValueError("no Next.js data in the page")
    return _Page[model].model_validate_json(found[1]).props.page


class FalabellaScraper(StoreScraper):
    def __init__(
        self,
        name: str,
        base_url: str,
        site: str,
        walk_last: frozenset[str] = frozenset(),
        max_rereads: int = 300,
        pause_seconds: float = 1.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """`site`: the first segment of the store's paths (`tottus-pe`). `walk_last`: ids of the
        departments that only repeat other departments' products (the store's own brand), so
        each product keeps its real department as category. `max_rereads`: the most products
        read again in one round, so a long list of open offers never outgrows the round limit."""
        self._name = name
        self._base_url = base_url
        self._site_url = f"{base_url}/{site}"
        self._walk_last = walk_last
        self._max_rereads = max_rereads
        # The last sku read again: the next round goes on after it.
        self._reread_after = ""
        self._pause_seconds = pause_seconds
        self._sleep = sleep

    @property
    def name(self) -> str:
        return self._name

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        found: dict[str, ScrapedProduct] = {}
        failed_in_a_row = 0
        for url in await self._departments(http):
            already = len(found)
            try:
                await self._read_department(http, url, found)
                failed_in_a_row = 0
            except HTTPError, ValueError:
                logger.exception("%s: reading %s failed, going on", self.name, url)
                failed_in_a_row += 1
            # One batch per department, with what was read even if a later page failed.
            if len(found) > already:
                yield list(found.values())[already:]
            if failed_in_a_row == FAILURES_BEFORE_GIVING_UP:
                raise StoreUnavailable(
                    f"{self.name}: {failed_in_a_row} departments failed in a row"
                )

    async def scrape_products(
        self, http: AsyncClient, skus: Sequence[str]
    ) -> AsyncIterator[Reread]:
        # A product has its own page and no request answers several.
        failed_in_a_row = 0
        for sku in self._next_rereads(skus):
            try:
                product = await self._read_product(http, sku)
            except HTTPError, ValueError:
                logger.exception("%s: re-reading %s failed, going on", self.name, sku)
                failed_in_a_row += 1
                if failed_in_a_row == FAILURES_BEFORE_GIVING_UP:
                    raise StoreUnavailable(
                        f"{self.name}: {failed_in_a_row} re-reads failed in a row"
                    ) from None
                continue
            failed_in_a_row = 0
            if product is None:
                yield Reread(self.name, [], [sku])
            else:
                yield Reread(self.name, [product], [])

    def _next_rereads(self, skus: Sequence[str]) -> list[str]:
        """The next `max_rereads` in sku order, going round, so every one gets its turn."""
        ordered = sorted(skus)
        start = bisect_right(ordered, self._reread_after)
        picked = (ordered[start:] + ordered[:start])[: self._max_rereads]
        if picked:
            self._reread_after = picked[-1]
        return picked

    async def _departments(self, http: AsyncClient) -> list[str]:
        response = await self._get(http, self._site_url)
        entries = _page_props(response.text, _Home).data.header.menu.entry.categories
        links = (e.item_url.href if isinstance(e.item_url, _Link) else e.item_url for e in entries)
        urls = dict.fromkeys(link for link in links if link and CATEGORY_ID.search(link))
        if not urls:
            raise ValueError(f"{self.name}: no department in the menu")
        return sorted(urls, key=self._goes_last)

    def _goes_last(self, url: str) -> bool:
        found = CATEGORY_ID.search(url)
        return found is not None and found[1] in self._walk_last

    async def _read_department(
        self, http: AsyncClient, url: str, found: dict[str, ScrapedProduct]
    ) -> None:
        number, pages = 1, 1
        while number <= pages:
            response = await self._get(http, url, {"page": number, "sortBy": WALK_ORDER})
            listing = _page_props(response.text, _Listing)
            pages = math.ceil(listing.pagination.count / listing.pagination.per_page)
            # The last crumb is the department itself, the same one a product page ends with.
            self._collect(listing.results, listing.crumbs[-1].label, found)
            number += 1

    def _collect(
        self, results: list[object], category: str, found: dict[str, ScrapedProduct]
    ) -> None:
        """One item that does not parse or that the contract refuses is skipped, not the page."""
        for entry in results:
            try:
                item = _Item.model_validate(entry)
                sku = f"{item.product_id}/{item.sku_id}"
                if sku in found:
                    continue
                product = self._product(
                    sku,
                    item.name,
                    item.url,
                    category,
                    item.prices,
                    next(iter(item.images), None),
                )
            except ValueError, ArithmeticError:
                logger.warning(
                    "%s: an item that does not parse was skipped: %.200r", self.name, entry
                )
                continue
            if product is not None:
                found[sku] = product

    async def _read_product(self, http: AsyncClient, sku: str) -> ScrapedProduct | None:
        """None when the store says the product cannot be bought now."""
        product_id, _, sku_id = sku.partition("/")
        try:
            # The site does not check the slug; the sku selects the variant.
            response = await self._get(http, f"{self._site_url}/articulo/{product_id}/x/{sku_id}")
        except HTTPStatusError as error:
            if error.response.status_code == 404:
                return None
            raise
        data = _page_props(response.text, _ProductData).product
        variant = next((v for v in data.variants if v.id == sku_id), None)
        if data.out_of_stock or variant is None or not variant.buyable:
            return None
        return self._product(
            sku,
            data.name,
            f"{self._site_url}/articulo/{data.id}/{data.slug}",
            data.crumbs[-1].label,
            variant.prices,
            next((media.url for media in variant.images), None),
        )

    def _product(
        self,
        sku: str,
        name: str,
        url: str,
        category: str,
        prices: list[_Price],
        image_url: str | None,
    ) -> ScrapedProduct | None:
        """None when there is no price without the store card."""
        # A thousands comma: "1,299.90".
        amounts = {p.type: Decimal(p.price[0].replace(",", "")) for p in prices if p.price}
        price = next((amounts[t] for t in CURRENT_PRICES if t in amounts), None)
        if price is None:
            return None
        return ScrapedProduct(
            store=self.name,
            sku=sku,
            name=name[:500],
            url=url,
            category=category,
            price=price,
            # A missing or lower regular price means no discount, never a negative one.
            list_price=max(amounts.get("normalPrice", price), price),
            image_url=image_url,
        )

    async def _get(
        self, http: AsyncClient, url: str, params: dict[str, str | int | list[str]] | None = None
    ) -> Response:
        return await polite_get(http, url, self._pause_seconds, self._sleep, params)
