---
id: SPEC-oechsle-promart-realplaza-scrapers
companions: []
sources: []
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents listed in frontmatter are for traceability — consult them only if you need narrative rationale or prose color this contract intentionally omits.

# Scrapers for Oechsle, Promart and Real Plaza

## Why

An opportunity to capture. The bot lists discounts from one store, Plaza Vea, so offers, topics and price-drop alerts cover a small slice of the Peruvian market. Oechsle and Promart expose the same VTEX JSON API as Plaza Vea, so they add large catalogs at low cost per page. Real Plaza was requested too, but it is a mall site with fixed-price promotions, not a shop with regular prices, so it is left for a separate feature (see Non-goals). The hard part is time: Plaza Vea alone takes about 5 hours per round, while the topics publish at most 140 offers per hour, so every store reads only the best discounts, not the whole catalog.

## Capabilities

- **CAP-1**
  - **intent:** The worker reads Oechsle's best-discounted products and saves each available one with its price, regular price, category, image and cart link, like Plaza Vea.
  - **success:** A unit test over a saved Oechsle response (`httpx.MockTransport`) yields `ScrapedProduct`s with `store="oechsle"`; a product with `ListPrice` 1699 and `Price` 969 keeps both values; an unavailable or zero-price item is skipped; the cart link is `/checkout/cart/add?sku=<itemId>&qty=1&seller=<sellerId>&sc=1`.

- **CAP-2**
  - **intent:** The worker reads Promart's best-discounted products the same way.
  - **success:** The same test over a saved Promart response yields `store="promart"` products, including one with `ListPrice` equal to `Price` saved with no discount.

- **CAP-3**
  - **intent:** Plaza Vea, Oechsle and Promart share one VTEX scraper class parametrized by store name, base URL and walk (full or capped), and Plaza Vea behaves exactly as before.
  - **success:** The existing Plaza Vea tests pass unchanged apart from the class name; `STORES` lists three scrapers built from that one class; products already saved under `plazavea` keep matching by `(store, sku)`.

- **CAP-4**
  - **intent:** A capped store reads, per department, its products in descending discount order and stops early, so a round of a new store takes minutes, not hours.
  - **success:** A test over saved pages shows a department read in discount order and stopped by whichever comes first: the page cap (default 5 pages, 250 items, a constructor parameter), or a page whose best discount is below 10% or that holds no discounted item. A live run of each new store, recorded in the story, finishes in at most 15 minutes and logs requests, minutes and products saved.

- **CAP-5**
  - **intent:** Each round re-reads the store's published, not yet ended offers directly, so an offer ends when its price goes back up even if its product left the top of its department.
  - **success:** With 120 open offers of a store, the round asks for them in 3 requests of 50 products (repeated `fq=productId`) and `SyncProductsHandler` receives their new prices; a product whose price went back up ends its offer in a test.

- **CAP-6**
  - **intent:** Plaza Vea reads with the same discount-first capped walk, so a round of the three stores takes minutes instead of hours.
  - **success:** `STORES` builds Plaza Vea with `pages_per_department` set; a live run, recorded in the story, reads it in at most 15 minutes and logs requests, minutes and products saved; the open offers of Plaza Vea are still re-read by CAP-5.

## Constraints

- Store names saved with products are exactly `plazavea`, `oechsle`, `promart`: the name is half of a product's identity and is shown in capitals in offer messages.
- Scrape politely: one store at a time, one request at a time, the shared HTTP client, a 0.5 s pause between requests. No Playwright or browser service for these stores.
- VTEX answers no `_from` above 2500 (HTTP 400 "Parameter _from can't be greater than 2500"): one query reads at most 2550 items. Intelligent Search stops at page 50 (2500 items) the same way.
- VTEX has no has-discount filter on these stores (a `productClusterIds` filter returns nothing, Intelligent Search facets are empty); the only lever is the sort. The legacy `O=OrderByBestDiscountDESC` is strictly descending on Plaza Vea and Oechsle but noisy on Promart (zero-discount items among the top pages), so a stop rule never stops on a single item, only on a whole page. Intelligent Search `sort=discount:desc` (`/api/io/_v/api/intelligent-search/product_search/`) is cleaner on Promart but returns `AvailableQuantity` instead of `IsAvailable`; the implementation picks one per store after a live check.
- Per-page latency: Plaza Vea 0.2-0.3 s, Oechsle and Promart 1.3-2.3 s. A full walk of Oechsle (~370k items) is about 5 hours and of Promart (~290k) about 4 hours.
- Seller rule on every store, as in Plaza Vea: the first item and seller with stock and `Price` above 0, whoever the seller is (own or marketplace).
- The scraper returns `ScrapedProduct`s and never touches the database, the bot or another store; a failing store is logged and skipped by `scrape_all`.
- A test never touches a live site; it reads a saved response.

## Non-goals

- No Real Plaza in this spec: its mall promotions are a separate feature, built later with their own model and bot message (decided 2026-12-16; tracked in `_bmad-output/implementation-artifacts/deferred-work.md`).
- No Playwright or browser service for Oechsle, Promart or Real Plaza.
- No new bot command, no change to discount rules, topics or the message format.
- No parallel scraping and no schema change: `ScrapedProduct` already carries what these stores return.
- No cross-store merge of the same marketplace product: the same third-party seller lists in all three stores, so one product can show under several store names with different skus.

## Success signal

After one round, `/tiendas` lists `plazavea`, `oechsle` and `promart`, and `/ofertas <category>` and the topics show discounted products from all three, each with a working link, cart link and image; a whole round of the three stores takes no more than 45 minutes.

## Assumptions

- Oechsle and Promart answer the same VTEX contract Plaza Vea's models parse (checked live on 2026-12-16).
- The cart link works unchanged on both new stores: checked live with anonymous sessions on all three, the add answers 302 to `/checkout/#/cart` and the cart then holds the item at the right price, with and without `sc=1` and with marketplace seller ids. Nothing was bought.
- Why only the best discounts is enough: the topics are 6 ranges of 10-69% and one of 70-99%, each at most 20 offers per hour, so at most 140 offers per hour are ever published (about 69 per hour in the last 24 h). The top 250 of each department by discount holds far more than that.
- "Only discounted" cannot shrink the walk by itself: of Plaza Vea's 364k saved products 75% have any discount, 72% have 10% or more, 46% 30% or more, 12% 50% or more, 0.4% 70% or more. The page cap does the bounding; the 10% floor only lets small departments stop early.
- Cap of 5 pages per department is my choice, as the cap was left to me. Estimated cost: Oechsle at most 190 requests (~8 min), Promart at most 160 (~7 min). It is a constructor parameter, to revisit after the first live run.
- Re-reading offers is cheap: repeated `fq=productId:<id>` returns up to 50 products per request (checked with two ids); the 1,638 open offers today cost about 33 requests per store.
- Playwright works in this project (the worker connects to the browser service and renders `realplaza.com` in ~6 s; `networkidle` never settles there, use `domcontentloaded`) but no target store needs it.
