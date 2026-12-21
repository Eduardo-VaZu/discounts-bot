---
id: SPEC-skip-unchanged-writes-and-conditional-get
companions: []
sources:
  - _bmad-output/planning-artifacts/research/technical-worker-time-and-resource-optimization-2026-12-21/research.md
---

> **Canonical contract.** This SPEC is the complete contract for what to build, test and validate. The research report in `sources:` is for traceability and rationale only.

# Skip unchanged writes and conditional requests

## Why

Every round the worker rewrites every product it reads: `SyncProductsHandler` sets `updated_at = now` on each row, so PostgreSQL writes a new row version even when nothing changed, and the old one waits for vacuum (research D2: PostgreSQL docs, "always performs a physical row update regardless of whether or not the data has changed"; default autovacuum starts at 20% dead rows). Price changes are rare next to rows read. A first-hand probe showed the promart.pe legacy search answers `If-None-Match` with `304` (research D1, one store), so an unchanged page need not be downloaded or parsed again.

**Constraint the research did not know:** `updated_at` is also the "last read" mark. `fresh()` in `ProductRepositoryAdapter` hides every product whose `updated_at` is older than `FRESH_FOR` (7 days) from search, offers, categories and topic backfill. A product that never changes must therefore still be touched now and then. Skipping the write for unchanged rows is only correct if the touch still happens before the 7-day window ends.

## Capabilities

- **CAP-1**
  - **intent:** A product read again with nothing changed is not written again, but is still touched often enough to stay fresh.
  - **success:** A second sync of the same products inside `TOUCH_AFTER` (1 day) issues no INSERT or UPDATE and leaves `updated_at` as it was. A product whose `updated_at` is `TOUCH_AFTER` or older gets it moved to now. A product with any changed field (price, list price, name, url, category, image, cart link, or a legacy `lowest_price` of null) is saved with `updated_at` moved to now, as before. A product aged 8 days comes back to search and offers after one sync, as before. The `PriceChange` list is identical to today's for every input.

- **CAP-2**
  - **intent:** A VTEX store that opted in answers each page request conditionally, so an unchanged page costs a `304` and no parsing.
  - **success:** With `conditional_get=True`, the second request for the same URL and parameters carries `If-None-Match` with the `ETag` of the last `200`. A `304` yields the same products the last `200` of that page yielded, so the round counts them as read. A `200` with a new `ETag` replaces the cached page. A page whose response has no `ETag` is never cached. The cache holds at most `MAX_CACHED_PAGES` pages and drops the oldest. The default is `conditional_get=False`; no store in `STORES` enables it until its spike (story 2) passes.

## Out of scope

- Skipping the database lookup of a page that returned `304` (one SELECT per chunk stays).
- Intelligent Search v1, HTTP/2, uvloop, bulk COPY/UNNEST paths (research: no evidence of gain for this workload).
- Changing `FRESH_FOR`, the schema, or any migration. Neither story touches a mapped model.
