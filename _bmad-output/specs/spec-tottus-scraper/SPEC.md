---
id: SPEC-tottus-scraper
companions:
  - tottus-site.md
sources:
  - ../../planning-artifacts/research/technical-falabella-sodimac-tottus-scrapers-2026-12-22/research.md
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents listed in frontmatter are for traceability — consult them only if you need narrative rationale or prose color this contract intentionally omits.

# Scraper for Tottus

## Why

An opportunity to capture. Tottus adds groceries and home goods to the offers the bot publishes. It runs on the same platform as Sodimac and Falabella and is the smallest and simplest of the three, so it is built first and proves the shared reader the other two will use.

## Capabilities

- **CAP-1**
  - **intent:** The worker reads every Tottus department and saves each product with its price, regular price, category, image and link.
  - **success:** A test over saved pages (`httpx.MockTransport`) yields one batch per department of `ScrapedProduct`s with `store="tottus"`, sku `{productId}/{skuId}`, the department label as category and `cart_url` empty; no sku comes twice; every page of a department is read and none past its last; a department that fails or is not a listing is logged and the next one is read; after three failures in a row the store gives up the round.

- **CAP-2**
  - **intent:** A product's saved price is what a buyer without the store card pays.
  - **success:** Tests show `price` = `eventPrice`, else `internetPrice`, else `normalPrice`; `list_price` = `normalPrice` when higher, else `price`; `cmrPrice` is never used; `"1,299.90"` parses as 1299.90.

- **CAP-3**
  - **intent:** Each round re-reads Tottus's open offers, so an offer ends when its price goes back up or the product stops selling.
  - **success:** Tests show one `Reread` per answered request; an answered product carries the same sku and category as in the walk; a 404, out of stock or not purchasable product is in `gone`; a failed request puts its sku in neither list; three failures in a row give up.

- **CAP-4**
  - **intent:** One platform scraper, parametrised by store, reads Tottus and can later be listed again for Sodimac and Falabella.
  - **success:** `STORES` holds one `FalabellaScraper` for `tottus`; the existing stores' tests pass, changed only where they list every store; `/tiendas` lists `tottus` after a round.

## Constraints

- Plain HTTP with the shared client; no browser.
- One request at a time to Tottus, with a 1 s pause; a 429 or 5xx is retried with a doubling pause, as the VTEX stores do.
- The store name is exactly `tottus`: it is half of a product's identity.
- The scraper never touches the database, the bot or another store.
- A test never touches a live site.

## Non-goals

- No Sodimac or Falabella in this spec.
- No discount filter and no page cap: the whole catalog is small enough to read.
- No cart link, no new bot command, no schema change.
- No merge of the same product across stores.

## Success signal

After a live round, recorded with its requests, minutes and products saved, `/tiendas` lists `tottus`, its discounted products appear in the topics with working links and images, and the round of the store took at most 20 minutes.

## Assumptions

- Price and stock of an anonymous request, with the site's default delivery zone, are good enough.
- A round of up to 20 minutes is acceptable: about 420 requests.
- Department-level category is enough for topic words.

## Open Questions

- Do Tottus listings include out-of-stock products? They carry no stock flag.
- Do price or stock depend on the delivery zone?
- Tottus's terms of use were not read. Is that acceptable?
- Does the deployment server get the same answers as the development machine?
