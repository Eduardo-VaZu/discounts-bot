# Digest: data and volume (Falabella / Sodimac / Tottus, Peru), round 1

Accessed: 2026-12-22 for every source.
Evidence level: "fetched" = page opened. "snippet" = only the search tool's summary or URL list was seen; re-check before relying on it.
Classes: official, code, vendor (commercial scraper listing), inference.

## Findings

### 1. Price types and CMR

| # | claim | source URL | publisher | pub_date | confidence | class |
|---|---|---|---|---|---|---|
| 1 | A public scraper takes the buyer price as `eventPrice` if present, else `internetPrice`, never `cmrPrice`; `normalPrice` is the struck-through list price. Developed against Falabella Chile, not Peru. | https://github.com/Tokosan/price_tracker/pull/20 (fetched) | Tokosan (GitHub) | 2026-10-02 | medium | code |
| 2 | `cmrPrice` is the price when paying with the CMR store card. `eventPrice` is present only when the site shows one. | https://apify.com/getascraper/falabella-scraper (fetched) | getascraper (Apify) | unknown | medium | vendor |
| 3 | During campaigns `eventPrice` replaces the `internetPrice` entry, so reading only `internetPrice` returns nothing for those products. | search result set on Apify Falabella actors; exact listing not identified (snippet) | Apify sellers | unknown | low | vendor |
| 4 | Falabella Peru promotion texts separate the CMR price from the non-CMR price, e.g. "Smart TV AOC 50” a s/ 999 exclusivo CMR (1,899 sin CMR)". STALE: 2020. | https://www.falabella.com.pe/static/staticContent/common/SAC/SAC-textosLegalesFPE.shtml (fetched, first 100k of 123k chars) | Falabella Peru | 2020 | high for 2020, low for today | official |
| 5 | The same legal page sets unit limits per promotion (e.g. "Máximo 1 unidad por promoción y transacción"). These are per-promotion; no general unit rule for CMR prices was seen. STALE: 2020. | same as #4 | Falabella Peru | 2020 | medium | official |
| 6 | Some CMR-exclusive promotions exclude the CMR Básica card. | search on Falabella Peru campaign terms; exact document not identified (snippet) | Falabella / Banco Falabella | 2026 (unconfirmed) | low | official |

### 2. Marketplace sellers

| # | claim | source URL | publisher | pub_date | confidence | class |
|---|---|---|---|---|---|---|
| 7 | Some payment promotions cover products sold by Falabella and by Marketplace sellers (campaign 2026-11-15 to 2026-12-15, already expired). | https://www.falabella.com.pe/falabella-pe/page/compra-ahora-y-paga-despues (snippet) | Falabella Peru | 2026-11 | low | official |
| 8 | Combined CMR Puntos + CMR card payment (from 2025-05-29: min 500 points, up to 99%) applies only to products sold directly by Falabella, Tottus and Sodimac. | Falabella Peru terms surfaced by search; exact page not identified (snippet) | Falabella Peru | 2025 | low | official |
| 9 | Sellers have their own listing URLs (`/falabella-pe/seller/<name>`), and category pages can filter by seller with `f.derived.variant.sellerId=FALABELLA`. | https://www.falabella.com.pe/falabella-pe/category/cat40481/Almohadas-y-fundas?facetSelected=true&f.derived.variant.sellerId=FALABELLA (URL from search index, not fetched) | Falabella Peru | unknown | medium | official URL |
| 10 | Listing data exposes `sellerName`, `sellerId` and a sponsored-ad flag. | https://apify.com/getascraper/falabella-scraper (fetched) | getascraper | unknown | medium | vendor |

### 3. Listing by discount

URLs seen in the search index (none fetched):

- https://www.falabella.com.pe/falabella-pe/collection/descuentos-cmr?page=2 (also `page=3`, `page=6`): a CMR-discount collection.
- https://www.falabella.com/falabella-cl/collection/descuentos (Chile; a Peru equivalent was not seen).
- https://www.falabella.com.pe/falabella-pe/category/cat780530/Refrigerador?facetSelected=true&f.range.derived.price.search=DESDE+S%2F+5.000&isPLP=1&kid=shopp13fc (price-range facet; facets follow `facetSelected=true&f.<field>=<value>`).
- https://www.falabella.com.pe/falabella-pe/category/cat40481/Almohadas-y-fundas?facetSelected=true&f.derived.variant.sellerId=FALABELLA (seller facet).

| # | claim | source URL | publisher | pub_date | confidence | class |
|---|---|---|---|---|---|---|
| 11 | No indexed page or public code showed a discount-percentage facet. A commercial actor offers `minDiscountPercent` / `onlyDiscounted`; it probably filters client-side from prices (not stated). | https://apify.com/getascraper/falabella-scraper (fetched) | getascraper | unknown | low (inference) | inference |

HYPOTHESIS for the lead's live test, UNVERIFIED (no source found): a facet named like `f.range.derived.variant.discount` may exist. Searches for it returned nothing. Get the real name by clicking the discount filter on a category page and copying the URL.

### 4. Volume, pagination, variants, IDs

| # | claim | source URL | publisher | pub_date | confidence | class |
|---|---|---|---|---|---|---|
| 12 | Falabella listing pages hold 48 products (two independent sources; neither confirmed for Peru specifically, none for Sodimac or Tottus). | https://apify.com/getascraper/falabella-scraper (fetched); https://github.com/felix-pastorc/falabella-catalog-etl (snippet) | getascraper; felix-pastorc | unknown | medium | vendor + code |
| 13 | That ETL reads `props.pageProps.results` and `props.pageProps.pagination` from `__NEXT_DATA__`, and stops after two empty pages. | https://github.com/felix-pastorc/falabella-catalog-etl (snippet) | felix-pastorc | unknown | medium-low | code |
| 14 | Deep page numbers can return no products, so page counts are unreliable. SINGLE-SOURCE, maximum page number not reported. | search result set on `__NEXT_DATA__` scrapers; exact listing not identified (snippet) | unknown | unknown | low | vendor |
| 15 | A Peru price project reports 792 Falabella and 1,152 Tottus categories. SINGLE-SOURCE. | https://github.com/Ox18/comprasperu/pull/8 (snippet) | Ox18 | unknown | low | code |
| 16 | `productId` (product) and `skuId` (one variant) are different IDs. | https://apify.com/getascraper/falabella-scraper (fetched) | getascraper | unknown | medium | vendor |
| 17 | A scraper tracks each size/colour by SKU (`variant_id`); a link with no SKU on a multi-variant product is pinned to `currentVariant`'s SKU. `OUT_OF_STOCK` = sold out; `NOT_FOUND` = missing. | https://github.com/Tokosan/price_tracker/pull/20 (fetched) | Tokosan | 2026-10-02 | high for that code | code |
| 18 | Falabella's JSON API `/s/browse/v3/product/cl` answered without a Cloudflare challenge while HTML product pages returned 403 to httpx (Chile; `/pe` not verified). | https://github.com/Tokosan/price_tracker/pull/20 (fetched) | Tokosan | 2026-10-02 | medium | code |

## Leads

- https://github.com/Ox18/comprasperu/pull/8 : Falabella and Tottus categories, offers, product-by-ID (Peru). Not opened; budget.
- https://github.com/jeanpaulapazamendoza-commits/webscraping : Tottus Peru via embedded Next.js data, category list in `targets.yaml` (snippet).
- https://github.com/mallendeo/chilean-scraper : lists Sodimac (Chile).
- https://github.com/felix-pastorc/falabella-catalog-etl : pagination fields.
- https://assets.ctfassets.net/jsyhqx93uo07/2pzszj9LY5EWbm5WJMF7MD/d3e8e5e347d66c21efc383e64cd75fc7/TC_CYBER___2_.pdf and https://assets.ctfassets.net/jsyhqx93uo07/7znD93bhQ8xR9AvZ8SERv6/a0a6428d18f055f90a57d5433507c804/T%C3%83_rminos_y_Condiciones_-_Campa%C3%83_as_Banco_Falabella_Cyber_Abril_2026.pdf : recent campaign terms, not opened.
- Falabella "Reglamento Interno Marketplace" (mentioned via https://sellerlink.falabella.com.pe/), not seen.

## Not found / unverified

- Official definition of `cmrPrice`, `eventPrice`, `internetPrice`, `normalPrice`.
- A current (2026) official statement of CMR price rules or unit limits; official rules on marketplace seller pricing.
- Which price a buyer without CMR pays is NOT confirmed officially for today's site. Evidence: code (#1) and 2020 legal text (#4).
- A discount-percentage facet or "ofertas" URL for Sodimac or Tottus.
- Catalog size for any of the three stores.
- Maximum reachable page per category.
- Sitemaps and category tree structure.
- Anything on Sodimac Peru pagination, IDs or price fields.

Budget used: 3 pages fetched, 13 tool calls before this write.
