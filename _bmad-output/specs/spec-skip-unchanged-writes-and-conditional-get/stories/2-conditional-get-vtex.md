# Story 2: Conditional GET in the VTEX scraper

Covers CAP-2 of `../SPEC.md`. Touches `VtexScraper` and `STORES`. Do story 1 first.

## Gate: the spike (live, manual, outside CI)

Evidence so far is one store at one moment: promart.pe legacy search returned HTTP/2, gzip, an `ETag`, and `304` for `If-None-Match`, with `cache-control: s-maxage=300`. Nothing yet shows the `ETag` changes when only one price on a page changes, or that plazavea and oechsle behave the same. A `304` is correct by HTTP rules whatever the ETag means, **unless the server's ETag fails to change when the content does**, which would freeze prices.

For each of plazavea, oechsle and promart:

1. Pick 3 discount-ordered pages (the ones the scraper reads). Every 15 minutes for 24 hours, record per page: ETag, status, and a hash of `(productId, price, listPrice)` of the body. Few requests, same pacing as the scraper.
2. **Pass** = zero cases where the content hash changed and the ETag did not, and at least one observed ETag change. A store with no observed content change in the window is inconclusive: extend the window, do not enable.
3. Record the result per store in this file. Only passing stores get `conditional_get=True` in `STORES`.

**Status:** code and tests done, no store enabled. Spike started 2026-12-22 with `../spike/conditional_get_spike.py`, in the container `conditional-get-spike`, for 24 h. It hashes availability too, not only the prices. To judge it, from the repo root:

```bash
docker compose run --rm --no-deps -e PYTHONPATH=/app -v "$PWD/_bmad-output/specs/spec-skip-unchanged-writes-and-conditional-get/spike:/spike" backend python /spike/conditional_get_spike.py report
```

Result per store: pending.

The cache also keeps each page's `total`, because a `304` does not have to repeat the `resources` header.

## Behavior

- `VtexScraper(..., conditional_get: bool = False)`. When true, `_get` for the product-search endpoint sends `If-None-Match` if it holds an ETag for that exact URL and parameters.
- Cache: `dict` keyed by the request URL with parameters, value `(etag, listings)`, where `listings` are the parsed `_Listing` objects of the last `200`. At most `MAX_CACHED_PAGES` (1000) entries; the oldest is dropped first.
- `200` with an `ETag`: store `(etag, parsed listings)`. `200` without an `ETag`: remove any entry for that key.
- `304`: reuse the cached listings, skip parsing. A `304` for a key with no entry is treated as a failed request (logged, retried once without the header).
- The category tree request is not conditional. Retries (429, 5xx) keep the header.
- The pause and one-request-at-a-time rules do not change: a `304` still costs its pause.

## Not changing

- `scrape_all`, `scrape_round`, the worker, the handler (a `304` page reaches it as the same products; story 1 then writes nothing).
- `RealPlazaScraper`.

## Tests, written first (`src/scraping/stores/tests/test_vtex.py`)

Use `MockTransport` and the existing `store_api`, `scraper`, `product` helpers; collect requests in `seen`.

1. First request carries no `If-None-Match`.
2. After a `200` with `ETag: "a"`, the second scrape of the same page sends `If-None-Match: "a"` (conditional on).
3. A `304` reply yields the same products as the previous `200`, with an empty body that would fail parsing if read.
4. A `200` with `ETag: "b"` replaces the cache: its products are yielded and the next request sends `"b"`.
5. A `200` with no `ETag` caches nothing: the next request has no header.
6. `conditional_get=False` (default) never sends the header, even when the server sends an `ETag`.
7. With `MAX_CACHED_PAGES` set to 2 in the test, the third distinct page evicts the first: re-reading the first sends no header.
8. A `304` with no cached entry is retried once without the header and the retry's `200` is used.
9. A 429 followed by success on a conditional request still sends the header on the retry.
10. `scrape_products` (re-read of open offers by sku) is not conditional.

`make test-unit`, `make lint` and `make typecheck` pass.

## Open decisions, for your review

1. **Cache lives in the scraper instance** and is lost on restart, so the first round after a restart is unconditional. Persisting ETags is not worth a table for this.
2. **Memory.** 1000 pages of 50 parsed listings per store is small next to the process; a bound exists because `pages_per_department=None` could otherwise cache a whole catalog.
3. **What a `304` saves.** The body transfer and the parse. The request, its pause and the database lookup stay. The gain is unmeasured; the spike also records body sizes and parse time per page so the report can say how big it is.
4. **CDN TTL of 300 s.** Any per-store interval under 5 minutes would re-read the same cached copy. Current intervals are far above that, so no change is proposed.
