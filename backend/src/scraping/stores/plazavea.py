"""PlazaVea, a VTEX store: its JSON API lists every product with its price, its price before the
discount and its category, so no HTML and no browser are needed."""

import asyncio
import logging
from collections.abc import AsyncIterator
from decimal import Decimal
from urllib.parse import quote

from httpx import AsyncClient, HTTPError, Response
from pydantic import BaseModel, Field, TypeAdapter

from src.scraping.store_scraper import StoreScraper
from src.use_cases.products.sync_products import ScrapedProduct

logger = logging.getLogger(__name__)

BASE_URL = "https://www.plazavea.com.pe"
TREE_DEPTH = 3
PAGE_SIZE = 50
# VTEX answers no item past this offset of one query.
QUERY_LIMIT = 2500
# Departments of the store's own plumbing: thousands of subcategories and no product to buy.
INTERNAL_DEPARTMENTS = frozenset({"O", "M", "FLUJO COMPRA - NO INACTIVAR"})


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


class PlazaVeaScraper(StoreScraper):
    def __init__(self, base_url: str = BASE_URL, pause_seconds: float = 0.5) -> None:
        self._base_url = base_url
        self._pause_seconds = pause_seconds

    @property
    def name(self) -> str:
        return "plazavea"

    async def scrape(self, http: AsyncClient) -> AsyncIterator[list[ScrapedProduct]]:
        tree = await self._get(http, f"/api/catalog_system/pub/category/tree/{TREE_DEPTH}", {})
        found: dict[str, ScrapedProduct] = {}
        for department in TypeAdapter(list[_Category]).validate_json(tree.content):
            if department.name in INTERNAL_DEPARTMENTS:
                continue
            already = len(found)
            await self._read_or_log(http, department, [department.id], [department.name], found)
            # One batch per department: the round saves it before it reads the next, so the
            # offers show up as the round goes and a restart loses one department, not all.
            if len(found) > already:
                yield list(found.values())[already:]

    async def _read_or_log(
        self,
        http: AsyncClient,
        category: _Category,
        ids: list[int],
        names: list[str],
        found: dict[str, ScrapedProduct],
    ) -> None:
        """One failed request costs its category, not the round: the sync never deletes a
        product, so a partial round is safe and the next one fills the gap."""
        try:
            await self._read(http, category, ids, names, found)
        except HTTPError:
            logger.exception("%s: reading %s failed, going on", self.name, "/".join(names))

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

    async def _page(
        self, http: AsyncClient, filter_: str, start: int
    ) -> tuple[list[_Listing], int]:
        response = await self._get(
            http,
            "/api/catalog_system/pub/products/search",
            {"fq": filter_, "_from": start, "_to": start + PAGE_SIZE - 1},
        )
        total = int(response.headers["resources"].rsplit("/", 1)[1])
        return TypeAdapter(list[_Listing]).validate_json(response.content), total

    async def _get(self, http: AsyncClient, path: str, params: dict[str, str | int]) -> Response:
        await asyncio.sleep(self._pause_seconds)  # one request at a time, never in a burst
        response = await http.get(self._base_url + path, params=params)
        response.raise_for_status()
        return response

    def _collect(
        self, listings: list[_Listing], names: list[str], found: dict[str, ScrapedProduct]
    ) -> None:
        for listing in listings:
            if listing.product_id in found:
                continue
            chosen = next(
                (
                    (item, seller)
                    for item in listing.items
                    for seller in item.sellers
                    if seller.offer.available and seller.offer.price > 0
                ),
                None,
            )
            if chosen is None:
                continue
            item, seller = chosen
            offer = seller.offer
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
