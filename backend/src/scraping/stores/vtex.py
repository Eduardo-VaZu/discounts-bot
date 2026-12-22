"""A VTEX store (Plaza Vea, Oechsle, Promart): its JSON API lists every product with its price,
its price before the discount and its category, so no HTML and no browser are needed."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from decimal import Decimal
from itertools import batched
from urllib.parse import quote

from httpx import AsyncClient, HTTPError, Response, TransportError
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from src.scraping.store_scraper import Reread, StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

logger = logging.getLogger(__name__)

TREE_DEPTH = 3
PAGE_SIZE = 50
# VTEX answers no item past this offset of one query.
QUERY_LIMIT = 2500
# The lowest minimum of any topic: a capped walk stops at a page with no product this far off.
MIN_DISCOUNT_PERCENT = 10
# A store that answers 429 or 5xx is asked again after a pause that doubles; the last attempt's
# error goes up. A 4xx other than 429 will not change by asking again.
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
ATTEMPTS = 3
BACKOFF_SECONDS = 2.0
MAX_RETRY_WAIT = 30.0
# Departments (or re-read chunks) that fail one after another, each already retried: the store
# is limiting or down, and going on only hits it harder.
FAILURES_BEFORE_GIVING_UP = 3
# Pages kept for conditional requests: a full walk would otherwise hold a whole catalog.
MAX_CACHED_PAGES = 1000


class StoreUnavailable(Exception):
    """The store failed several requests in a row after retrying: the round gives it up."""


class _Category(BaseModel):
    id: int
    name: str
    children: list[_Category] = []


class _Offer(BaseModel):
    price: Decimal = Field(alias="Price")
    list_price: Decimal = Field(alias="ListPrice")
    available: bool = Field(alias="IsAvailable")


class _Seller(BaseModel):
    seller_id: str = Field(alias="sellerId")
    offer: _Offer = Field(alias="commertialOffer")


class _Image(BaseModel):
    url: str = Field(alias="imageUrl")


class _Item(BaseModel):
    item_id: str = Field(alias="itemId")
    sellers: list[_Seller]
    images: list[_Image] = []


class _Listing(BaseModel):
    product_id: str = Field(alias="productId")
    name: str = Field(alias="productName")
    link: str
    categories: list[str] = Field(default_factory=list)  # deepest first: "/Bebidas/Gaseosas/"
    items: list[_Item]


class VtexScraper(StoreScraper):
    def __init__(
        self,
        name: str,
        base_url: str,
        internal_departments: frozenset[str] = frozenset(),
        pause_seconds: float = 0.5,
        pages_per_department: int | None = None,
        interval_minutes: int | None = None,
        conditional_get: bool = False,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        """`internal_departments`: the store's own plumbing departments, with thousands of
        subcategories and no product to buy. `pages_per_department`: None reads every product;
        a number reads only that many pages of each department, biggest discount first.
        `interval_minutes`: how often to read this store, None for the general interval.
        `conditional_get`: ask again for a page with its ETag and reuse it on a 304. Only for a
        store whose ETag was checked to change with its prices, or they would freeze."""
        self._name = name
        self._base_url = base_url
        self._internal_departments = internal_departments
        self._pause_seconds = pause_seconds
        self._pages_per_department = pages_per_department
        self._interval_minutes = interval_minutes
        self._conditional_get = conditional_get
        # (filter, start, order) -> (ETag, listings, total) of the last 200. Lost on restart.
        self._cached_pages: dict[tuple[str, int, str | None], tuple[str, list[_Listing], int]] = {}
        self._sleep = sleep

    @property
    def name(self) -> str:
        return self._name

    @property
    def interval_minutes(self) -> int | None:
        return self._interval_minutes

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        tree = await self._get(http, f"/api/catalog_system/pub/category/tree/{TREE_DEPTH}", {})
        found: dict[str, ScrapedProduct] = {}
        failed_in_a_row = 0
        for department in TypeAdapter(list[_Category]).validate_json(tree.content):
            if department.name in self._internal_departments:
                continue
            already = len(found)
            ok = await self._read_or_log(
                http, department, [department.id], [department.name], found
            )
            # One batch per department: the round saves it before it reads the next, so the
            # offers show up as the round goes and a restart loses one department, not all.
            if len(found) > already:
                yield list(found.values())[already:]
            failed_in_a_row = 0 if ok else failed_in_a_row + 1
            if failed_in_a_row == FAILURES_BEFORE_GIVING_UP:
                raise StoreUnavailable(
                    f"{self.name}: {failed_in_a_row} departments failed in a row"
                )

    async def scrape_products(
        self, http: AsyncClient, skus: Sequence[str]
    ) -> AsyncIterator[Reread]:
        # A sku is the product id, and VTEX answers every `fq=productId:<id>` it is given.
        failed_in_a_row = 0
        for chunk in batched(skus, PAGE_SIZE, strict=False):
            found: dict[str, ScrapedProduct] = {}
            try:
                response = await self._get(
                    http,
                    "/api/catalog_system/pub/products/search",
                    {
                        "fq": [f"productId:{sku}" for sku in chunk],
                        "_from": 0,
                        "_to": PAGE_SIZE - 1,
                    },
                )
                listings = self._listings(response.content)
            except HTTPError, ValueError:
                logger.exception(
                    "%s: re-reading %d products failed, going on", self.name, len(chunk)
                )
                failed_in_a_row += 1
                if failed_in_a_row == FAILURES_BEFORE_GIVING_UP:
                    raise StoreUnavailable(
                        f"{self.name}: {failed_in_a_row} re-read chunks failed in a row"
                    ) from None
                continue
            failed_in_a_row = 0
            # A listing with no category is left alone: its saved category is not guessed.
            self._collect([entry for entry in listings if entry.categories], [], found)
            # Not listed, or listed with nothing to buy: either way the offer cannot be taken.
            buyable = {entry.product_id for entry in listings if self._buyable(entry)}
            gone = [sku for sku in chunk if sku not in buyable]
            if found or gone:
                yield Reread(self.name, list(found.values()), gone)

    async def _read_or_log(
        self,
        http: AsyncClient,
        category: _Category,
        ids: list[int],
        names: list[str],
        found: dict[str, ScrapedProduct],
    ) -> bool:
        """One failed request costs its category, not the round: the sync never deletes a
        product, so a partial round is safe and the next one fills the gap. A page the store
        answers with something that is not its JSON (a block page, no total) fails the same way.
        Whether the category was read."""
        try:
            await self._read(http, category, ids, names, found)
        except HTTPError, ValueError:
            logger.exception("%s: reading %s failed, going on", self.name, "/".join(names))
            return False
        return True

    async def _read(
        self,
        http: AsyncClient,
        category: _Category,
        ids: list[int],
        names: list[str],
        found: dict[str, ScrapedProduct],
    ) -> None:
        """A category holds the products of all its children: read it whole when VTEX can serve
        it, otherwise read its children one by one."""
        if self._pages_per_department is not None:
            pages = self._pages_per_department
            await self._read_best_discounts(http, category, names, found, pages)
            return
        filter_ = "C:/" + "/".join(str(i) for i in ids) + "/"
        listings, total = await self._page(http, filter_, 0)
        if total > QUERY_LIMIT and category.children:
            for child in category.children:
                await self._read_or_log(http, child, [*ids, child.id], [*names, child.name], found)
            return
        if total > QUERY_LIMIT:
            logger.warning(
                "%s: %s has %d products, only %d are read", self.name, filter_, total, QUERY_LIMIT
            )
        self._collect(listings, names, found)
        for start in range(PAGE_SIZE, min(total, QUERY_LIMIT), PAGE_SIZE):
            listings, _ = await self._page(http, filter_, start)
            self._collect(listings, names, found)

    async def _read_best_discounts(
        self,
        http: AsyncClient,
        department: _Category,
        names: list[str],
        found: dict[str, ScrapedProduct],
        max_pages: int,
    ) -> None:
        """The department itself, never its children: the cap is far under the query limit.
        Stops by whole page, never by one product: some stores sort the top pages loosely."""
        filter_ = f"C:/{department.id}/"
        for start in range(0, max_pages * PAGE_SIZE, PAGE_SIZE):
            listings, total = await self._page(http, filter_, start, "OrderByBestDiscountDESC")
            self._collect(listings, names, found)
            worth_going_on = any(self._is_discounted(listing) for listing in listings)
            if not worth_going_on or start + PAGE_SIZE >= total:
                return

    def _is_discounted(self, listing: _Listing) -> bool:
        chosen = self._buyable(listing)
        if chosen is None:
            return False
        offer = chosen[1].offer
        return offer.price * 100 <= offer.list_price * (100 - MIN_DISCOUNT_PERCENT)

    async def _page(
        self, http: AsyncClient, filter_: str, start: int, order: str | None = None
    ) -> tuple[list[_Listing], int]:
        params: Mapping[str, str | int | list[str]] = {
            "fq": filter_,
            "_from": start,
            "_to": start + PAGE_SIZE - 1,
        }
        if order is not None:
            params["O"] = order
        path = "/api/catalog_system/pub/products/search"
        key = (filter_, start, order)
        cached = self._cached_pages.get(key)
        headers = {"If-None-Match": cached[0]} if cached else {}
        response = await self._get(http, path, params, headers)
        if response.status_code == 304:
            if cached:
                return cached[1], cached[2]
            logger.warning("%s: 304 for %s, which is not cached, asking again", self.name, key)
            response = await self._get(http, path, params)
            response.raise_for_status()  # a second 304 fails the page
        # "0-49/312": a missing header leaves "" and int() refuses it, which fails this page.
        total = int(response.headers.get("resources", "").rsplit("/", 1)[-1])
        listings = self._listings(response.content)
        if self._conditional_get:
            self._cache_page(key, response.headers.get("ETag"), listings, total)
        return listings, total

    def _cache_page(
        self,
        key: tuple[str, int, str | None],
        etag: str | None,
        listings: list[_Listing],
        total: int,
    ) -> None:
        """A page without an ETag cannot be asked conditionally: what was cached for it goes."""
        self._cached_pages.pop(key, None)  # re-added below, as the newest
        if etag is None:
            return
        if len(self._cached_pages) >= MAX_CACHED_PAGES:
            del self._cached_pages[next(iter(self._cached_pages))]
        self._cached_pages[key] = (etag, listings, total)

    def _listings(self, content: bytes) -> list[_Listing]:
        """The listings of an answer. One that does not parse is skipped, not the page."""
        listings: list[_Listing] = []
        for entry in TypeAdapter(list[object]).validate_json(content):
            try:
                listings.append(_Listing.model_validate(entry))
            except ValidationError:
                logger.warning(
                    "%s: a listing that does not parse was skipped: %.200r", self.name, entry
                )
        return listings

    async def _get(
        self,
        http: AsyncClient,
        path: str,
        params: Mapping[str, str | int | list[str]],
        headers: Mapping[str, str] | None = None,
    ) -> Response:
        """A 304 comes back as it is: only the caller knows what it asked conditionally."""
        for attempt in range(1, ATTEMPTS):
            await self._sleep(self._pause_seconds)  # one request at a time, never in a burst
            try:
                response = await http.get(self._base_url + path, params=params, headers=headers)
            except TransportError:
                await self._sleep(self._wait(attempt, None))
                continue
            if response.status_code not in RETRY_STATUSES:
                if response.status_code != 304:
                    response.raise_for_status()
                return response
            await self._sleep(self._wait(attempt, response.headers.get("Retry-After")))
        await self._sleep(self._pause_seconds)
        response = await http.get(self._base_url + path, params=params, headers=headers)
        if response.status_code != 304:
            response.raise_for_status()
        return response

    @staticmethod
    def _wait(attempt: int, retry_after: str | None) -> float:
        """What the store asks for (seconds), else a pause that doubles with each attempt."""
        if retry_after is not None and retry_after.isdigit():
            return min(float(retry_after), MAX_RETRY_WAIT)
        return BACKOFF_SECONDS * 2 ** (attempt - 1)

    @staticmethod
    def _buyable(listing: _Listing) -> tuple[_Item, _Seller] | None:
        """The first item and seller that can be bought: available and with a price."""
        return next(
            (
                (item, seller)
                for item in listing.items
                for seller in item.sellers
                if seller.offer.available and seller.offer.price > 0
            ),
            None,
        )

    def _collect(
        self, listings: list[_Listing], names: list[str], found: dict[str, ScrapedProduct]
    ) -> None:
        for listing in listings:
            if listing.product_id in found:
                continue
            chosen = self._buyable(listing)
            if chosen is None:
                continue
            item, seller = chosen
            offer = seller.offer
            try:
                found[listing.product_id] = ScrapedProduct(
                    store=self.name,
                    sku=listing.product_id,
                    name=listing.name,
                    # Some links carry a space, which breaks them in a chat.
                    url=quote(listing.link, safe=":/?&=%#"),
                    category=listing.categories[0].strip("/")
                    if listing.categories
                    else "/".join(names),
                    image_url=quote(item.images[0].url, safe=":/?&=%#") if item.images else None,
                    cart_url=f"{self._base_url}/checkout/cart/add?sku={quote(item.item_id)}"
                    f"&qty=1&seller={quote(seller.seller_id)}&sc=1",
                    price=offer.price,
                    # A missing or lower regular price means no discount, never a negative one.
                    list_price=max(offer.list_price, offer.price),
                )
            except ValidationError:
                logger.warning(
                    "%s: product %s was skipped, the model refuses it",
                    self.name,
                    listing.product_id,
                )
