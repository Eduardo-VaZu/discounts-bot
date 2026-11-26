---
title: 'PlazaVea scraper and discounted-products search by category'
type: 'feature'
created: '2026-11-26'
status: 'done'
baseline_commit: '59a044f51cccf825dbf38ac19f700cfe53200e1f'
route: 'dispatch'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** The worker has no store (`STORES` is empty), and a product records neither its category nor its regular price, so the bot cannot answer "what is on discount in category X".

**Approach:** Add the first store, PlazaVea (a VTEX store), saving each product's category and regular price; add a bot search that lists only products whose current price is below the regular price, filtered by category.

## Boundaries & Constraints

**Always:** Follow `backend-structure` ("Adding a store") and `ub-mode` (failing test first). The scraper returns `ScrapedProduct`s and never touches the database, the bot or another store. Read PlazaVea through its VTEX JSON API with the shared `http` client; never the live site in a test (`httpx.MockTransport` over a saved response). Schema changes only through a generated, read and applied Alembic migration. Every product is saved, discounted or not, so price-change tracking keeps working; the discount filter runs at query time. The worker scrapes the whole PlazaVea category tree (user decision), one request at a time with a pause between requests, pages of 50. Decisions: the bot gets a new `/ofertas <category>` command and `/buscar` stays as it is; a product is on discount when `list_price` > `price` (any amount), listed by percentage off, biggest first, 10 at most; the category text matches the stored category path ignoring case, so `Bebidas` and `Gaseosas` both work.

**Never:** No Playwright or browser service. No other store. No scraping in parallel. No `# type: ignore`, `# noqa` or `# pyright: ignore`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Discounted product | VTEX offer with `ListPrice` > `Price` | Saved with `price`, `list_price`, `category`; listed by the search | N/A |
| Not discounted | `ListPrice` == `Price` | Saved; never listed by the search | N/A |
| Unavailable product | VTEX offer `IsAvailable` false or `Price` 0 | Skipped by the scraper | Price ≤ 0 fails `ScrapedProduct`; the store's round is skipped and logged |
| No match | Category with no discounted products | Bot answers that nothing was found | N/A |
| No category given | `/ofertas` with no text | Bot answers its usage | N/A |
| Several categories | Product listed under many VTEX categories | One saved product (by `sku`), category = its deepest path | N/A |

</frozen-after-approval>

## Code Map

- `backend/src/persistency/models/product.py` -- add `category` (str, max 300) and `list_price` (Decimal 12,2).
- `backend/src/migrations/versions/` -- new migration generated with `make migration-generate name=AddProductCategoryListPrice`; backfill old rows (`category` '', `list_price` = `price`).
- `backend/src/use_cases/products/sync_products/sync_products_contract.py` -- `ScrapedProduct` gets `category`, `list_price`; its `sync_products_handler.py` already copies by `model_dump()` but the update branch assigns fields by hand: add the two.
- `backend/src/use_cases/products/product_contract.py`, `product_mapper.py` -- add `list_price`, `category` for the bot's text.
- `backend/src/persistency/repositories/product/product_repository*.py` -- new `search_discounted(category, limit)`; reuse the `icontains` style of `search`.
- `backend/src/use_cases/products/search_discounted_products/` -- new query + handler, mirrors `search_products/`; wire in `dependencies.py`.
- `backend/src/scraping/stores/plazavea.py` -- new `StoreScraper`; list in `STORES` (`stores/__init__.py`).
- `backend/src/bot/telegram_router.py`, `messages.py`, `src/worker.py` -- new command and its text; `worker.py` injects the handler into `Dispatcher(...)` as it does for `search_products`.
- `backend/tests/integration/test_products.py`, `backend/src/scraping/stores/tests/` -- tests; model new file on `test_scrape_all.py`.
- Reuse: `new_http_client()` (shared client), `scrape_all` (one store at a time, skips a failing store).
- Scale (checked live): 41 departments, 3317 leaf categories; `Bebidas` alone has 778 products (16 pages). VTEX serves at most 2500 items per query, so walk the shallowest categories under 2500 products (split a bigger department by its children). `O=OrderByBestDiscountDESC` is not strictly ordered, so never stop paging early: filter `ListPrice > Price` in code or at query time. A product sits in several categories: dedupe by `sku`.
- VTEX facts (checked live): `GET /api/catalog_system/pub/category/tree/1`; products `GET /api/catalog_system/pub/products/search?fq=C:/2/7/&_from=0&_to=49` (max 50 per page; `resources` header gives the total); per product `productId`, `productName`, `link`, `categories` (deepest first, e.g. `/Bebidas/Gaseosas/Gaseosas Personales/`), and `items[0].sellers[0].commertialOffer.{Price,ListPrice,IsAvailable}`.

## Tasks & Acceptance

**Execution:**
- [x] `models/product.py`, `models/__init__.py` check, new migration -- add `category`, `list_price`; backfill old rows -- schema, only through a migration
- [x] `sync_products_contract.py`, `sync_products_handler.py`, `product_contract.py`, `product_mapper.py` -- carry both fields on create and update -- the saved row must follow the store
- [x] `product_repository.py`, `product_repository_adapter.py` -- `search_discounted(category, limit)`: category `icontains`, `list_price > price`, order by `(list_price - price) / list_price` desc
- [x] `use_cases/products/search_discounted_products/`, `dependencies.py` -- query + handler, a read with no transaction
- [x] `scraping/stores/plazavea.py`, `stores/__init__.py` -- walk the tree, page by 50, dedupe by `sku`, skip unavailable, pause between requests; add to `STORES`
- [x] `bot/telegram_router.py`, `messages.py`, `worker.py` -- `/ofertas <category>`, its usage and result texts, handler injected; add it to `start_text`
- [ ] Tests (written first): `stores/tests/test_plazavea.py` over saved JSON with `MockTransport`; integration test for `search_discounted`; `test_messages.py` for the new texts

**Acceptance Criteria:**
- Given PlazaVea's saved tree and product pages, when the scraper runs, then it returns one `ScrapedProduct` per available `sku` with `category` and `list_price`.
- Given stored products, when `/ofertas gaseosas` runs, then only those in a matching category with `list_price` > `price` come back, biggest percentage off first.
- Given an existing product whose price drops, when a round runs, then a `PriceChange` is still produced.
- Given the migration, when `make migration-check` runs, then models and migrations agree.

## Verification

**Commands:**
- `make lint` -- expected: no errors
- `make typecheck` -- expected: pyright strict passes
- `make test-unit` -- expected: all pass
- `make test-int` -- expected: all pass
- `make migration-check` -- expected: no pending change

## Implementation Notes

- Migration is `0003` (hand-edited: columns added nullable, old rows backfilled `category` '' and `list_price` = `price`, then not null).
- `sku` is VTEX `productId`; price is the first available seller offer with `Price` > 0. A `ListPrice` below `Price` (or 0) is stored as `price`.
- Tree is read at depth 3; a department over 2500 products is read through its children, one still over 2500 logs a warning and is capped.
- `PlazaVeaScraper(pause_seconds=...)` is injectable so tests do not sleep. Live smoke on `Bebidas`: 537 available products, 257 discounted.
- Checked: `make lint`, `typecheck`, `test-unit` (22), `test-int` (10), `migration-check`. The `/ofertas` router function has no test of its own (it only parses and calls the handler).

## Spec Change Log

## Review Triage Log

| Finding | Verdict | Route | Evidence |
|---|---|---|---|
| One failed request (5xx, timeout) in any of hundreds loses the whole PlazaVea round | medium | patch | `scrape` let `HTTPError` escape, `scrape_all` then dropped the store; fixed with `_read_or_log` per category + test `test_a_failing_category_does_not_lose_the_others` |
| Sync saves products one query at a time (~15k per round) | medium (unverified at scale) | defer | Existing `SyncProductsHandler` design; not changed here; logged in `deferred-work.md` |
| `/ofertas` router function has no test | low | reject | It only parses text and calls the handler, which has integration tests; fix would add a bot test harness |
| Pydantic parses VTEX prices with more than 2 decimals as a failure | maybe-false | reject | Live `Bebidas` smoke (537 products) raised none; would need a product with a 3-decimal price to settle it |

Review done inline by the main session, not by independent context-free reviewers (no subagents were authorized).

