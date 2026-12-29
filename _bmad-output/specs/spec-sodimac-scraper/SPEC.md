---
id: SPEC-sodimac-scraper
companions:
  - sodimac-site.md
  - ../spec-tottus-scraper/tottus-site.md
sources:
  - ../../planning-artifacts/research/technical-falabella-sodimac-tottus-scrapers-2026-12-22/research.md
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents listed in frontmatter are for traceability — consult them only if you need narrative rationale or prose color this contract intentionally omits. Where `sodimac-site.md` and `tottus-site.md` differ, `sodimac-site.md` wins.

# Scraper for Sodimac

## Why

An opportunity to capture. Sodimac adds home improvement, furniture and appliances to the offers the bot publishes. It runs on the platform the Tottus reader already handles. Unlike Tottus it sells inside a marketplace, and its catalog is nearly twice as large, which decides where it is read from and how often.

## Capabilities

- **CAP-1**
  - **intent:** The worker reads every department of the catalog Sodimac itself sells and saves each product with its price, regular price, category, image and link.
  - **success:** A test over saved pages (`httpx.MockTransport`) yields one batch per department of `ScrapedProduct`s with `store="sodimac"`, sku `{productId}/{skuId}`, the department name as category, a `sodimac.com.pe` link and `cart_url` empty; no sku comes twice; every page of a department is read and none past its last; an item of another seller is skipped; a department that fails is logged and the next one is read; after three failures in a row the store gives up the round; a seller page without departments fails the round.

- **CAP-2**
  - **intent:** A product's saved price is what a buyer without the store card pays.
  - **success:** A Sodimac test shows `price` = `eventPrice`, else `internetPrice`, else `normalPrice`; `list_price` = `normalPrice` when higher, else `price`; `cmrPrice` is never used.

- **CAP-3**
  - **intent:** Each round re-reads Sodimac's open offers the walk did not see, so an offer ends when its price goes back up or Sodimac stops selling it.
  - **success:** Tests show one `Reread` per answered request; an answered product has the same sku, link and category as in the walk; a 404, out of stock, not purchasable, missing variant or a variant Sodimac no longer sells is in `gone`; a failed request puts its sku in neither list; at most 150 are read per round, in turn; three failures in a row give up.

- **CAP-4**
  - **intent:** Sodimac is read every 120 minutes, so the bot is not requesting the site almost without pause.
  - **success:** A test shows the `sodimac` store's interval is 120 minutes and every other store's is unchanged.

- **CAP-5**
  - **intent:** The one platform scraper serves Tottus and Sodimac.
  - **success:** `STORES` holds a `FalabellaScraper` for `tottus` and one for `sodimac`; the Tottus tests pass without changes to what they expect; the other tests change only where they list every store; `/tiendas` lists `sodimac` after a round.

## Constraints

- Sodimac is read from `falabella.com.pe` filtered to the seller Sodimac. The scraper sends no request to `sodimac.com.pe`; only the saved links point there.
- Departments are walked sorted by price: in the default order about a quarter of a department never shows.
- Plain HTTP with the shared client; no browser.
- One request at a time to `falabella.com.pe`, with a 1 s pause; a 429 or 5xx is retried with a doubling pause (`polite_get`).
- A round, re-reads included, fits the general round limit (60 minutes) without changing it.
- The store name is exactly `sodimac`: it is half of a product's identity.
- The scraper never touches the database, the bot or another store.
- A test never touches a live site.

## Non-goals

- No marketplace sellers, and no Falabella or Tottus products sold there. They belong to a later Falabella spec.
- No discount filter: the whole Sodimac catalog is read.
- No cart link, no new bot command, no schema change.
- No merge of the same product across stores.

## Success signal

A live round, recorded with its requests, minutes and products saved, reads at least 34,000 distinct products in at most 50 minutes; `/tiendas` lists `sodimac`, and its discounted products appear in the topics with working links and images.

## Assumptions

- About 98% of the catalog per round is acceptable.
- Price and stock of an anonymous request, with the site's default delivery zone, are good enough.
- Department-level category is enough for topic words. `Especiales` is a catch-all and is walked last.

## Open Questions

- Do price or stock depend on the delivery zone?
- Do listings include out-of-stock products? They carry no stock flag.
- Which departments repeat each other's products? It decides the walk order, and so the saved category.
- Falabella's and Sodimac's terms claim intellectual property over site content; no clause on bots was found. Is that acceptable?
- Does the deployment server get the same answers as the development machine?
- If a live round passes 50 minutes, what gives first: fewer re-reads, or a discount filter?
