"""Gate of story 2: does a VTEX store's ETag change whenever the prices of a page change?

Live and manual, never CI. With no argument it samples for 24 h and appends to samples.jsonl
beside this file; with `report` it judges what is there. Run again to widen the window."""

import asyncio
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

from httpx import AsyncClient, HTTPError

from src.scraping.http_client import new_http_client

STORES = {
    "plazavea": "https://www.plazavea.com.pe",
    "oechsle": "https://www.oechsle.pe",
    "promart": "https://www.promart.pe",
}
INTERNAL = {"O", "M", "FLUJO COMPRA - NO INACTIVAR"}
PAGES = 3
EVERY_SECONDS = 15 * 60
WINDOW_SECONDS = 24 * 60 * 60
PAUSE_SECONDS = 0.5
SAMPLES = Path(__file__).with_name("samples.jsonl")


def page_url(base: str, department: int) -> str:
    """The first page of a department as the capped walk asks for it."""
    return (
        f"{base}/api/catalog_system/pub/products/search"
        f"?fq=C:/{department}/&_from=0&_to=49&O=OrderByBestDiscountDESC"
    )


def fingerprint(listings: list[Any]) -> str:
    """What the scraper would save differently: price, list price and availability."""
    seen = [
        (
            listing["productId"],
            [
                [
                    (seller["commertialOffer"][field])
                    for field in ("Price", "ListPrice", "IsAvailable")
                ]
                for item in listing["items"]
                for seller in item["sellers"]
            ],
        )
        for listing in listings
    ]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()


async def pages_of(http: AsyncClient, base: str) -> list[str]:
    """The first departments with a full page: a near empty one would never change."""
    tree = (await http.get(f"{base}/api/catalog_system/pub/category/tree/1")).json()
    urls: list[str] = []
    for department in tree:
        if department["name"] in INTERNAL:
            continue
        await asyncio.sleep(PAUSE_SECONDS)
        url = page_url(base, department["id"])
        if len((await http.get(url)).json()) == 50:
            urls.append(url)
        if len(urls) == PAGES:
            break
    return urls


async def sample(http: AsyncClient, store: str, url: str) -> dict[str, Any]:
    await asyncio.sleep(PAUSE_SECONDS)
    response = await http.get(url)
    response.raise_for_status()
    started = time.perf_counter()
    listings = response.json()
    parse_ms = (time.perf_counter() - started) * 1000
    etag = response.headers.get("ETag")
    conditional = None
    if etag is not None:
        await asyncio.sleep(PAUSE_SECONDS)
        conditional = (await http.get(url, headers={"If-None-Match": etag})).status_code
    return {
        "at": time.time(),
        "store": store,
        "url": url,
        "status": response.status_code,
        "etag": etag,
        "hash": fingerprint(listings),
        "bytes": len(response.content),
        "parse_ms": round(parse_ms, 1),
        "conditional_status": conditional,
    }


async def collect() -> None:
    async with new_http_client() as http:
        pages = {store: await pages_of(http, base) for store, base in STORES.items()}
        end = time.time() + WINDOW_SECONDS
        while time.time() < end:
            for store, urls in pages.items():
                for url in urls:
                    try:
                        row = await sample(http, store, url)
                    except (HTTPError, ValueError, KeyError) as error:
                        print(f"{store}: {url} failed: {error!r}", flush=True)
                        continue
                    with SAMPLES.open("a") as file:
                        file.write(json.dumps(row) + "\n")
            print(f"round done {time.strftime('%F %T')}", flush=True)
            await asyncio.sleep(EVERY_SECONDS)


def verdict(rows: list[dict[str, Any]]) -> str:
    """Of one store's samples, in time order. A price change under the same ETag fails it."""
    last: dict[str, dict[str, Any]] = {}
    frozen = changed = etag_changes = answered_304 = 0
    for row in rows:
        answered_304 += row["conditional_status"] == 304
        before = last.get(row["url"])
        last[row["url"]] = row
        if before is None or row["etag"] is None or before["etag"] is None:
            continue
        etag_changes += row["etag"] != before["etag"]
        changed += row["hash"] != before["hash"]
        frozen += row["hash"] != before["hash"] and row["etag"] == before["etag"]
    if frozen:
        result = "FAIL"
    elif changed and etag_changes:
        result = "PASS"
    else:
        result = "INCONCLUSIVE"
    size = sum(row["bytes"] for row in rows) / len(rows) / 1024
    parse = sum(row["parse_ms"] for row in rows) / len(rows)
    return (
        f"{result}: {len(rows)} samples, {changed} content changes, {etag_changes} ETag changes, "
        f"{frozen} changes under the same ETag, {answered_304} answers 304, "
        f"{size:.0f} KiB and {parse:.1f} ms of parsing per page"
    )


def self_check() -> None:
    def row(etag: str, content: str) -> dict[str, Any]:
        return {
            "url": "u",
            "etag": etag,
            "hash": content,
            "bytes": 1,
            "parse_ms": 1,
            "conditional_status": 304,
        }

    assert verdict([row("a", "1"), row("a", "2")]).startswith("FAIL")
    assert verdict([row("a", "1"), row("b", "2")]).startswith("PASS")
    assert verdict([row("a", "1"), row("b", "1")]).startswith("INCONCLUSIVE")


def report() -> None:
    rows = [json.loads(line) for line in SAMPLES.read_text().splitlines()]
    for store in STORES:
        mine = [row for row in rows if row["store"] == store]
        print(f"{store}: {verdict(mine) if mine else 'no samples'}")


if __name__ == "__main__":
    self_check()
    if sys.argv[1:] == ["report"]:
        report()
    else:
        asyncio.run(collect())
