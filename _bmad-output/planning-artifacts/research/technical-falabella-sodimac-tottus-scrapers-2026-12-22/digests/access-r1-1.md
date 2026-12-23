# Digest access-r1-1: access to Falabella, Sodimac and Tottus (Peru)

Accessed: 2026-12-22 (all sources).

Limits of this pass:
- Only three pages were read directly (the felix-pastorc README, the abotapi Apify page, the El-Seve repository page). One more fetch (javier26x) returned 404.
- Claims of class `search-snippet` come from search result summaries. The page itself was not read. Treat them as leads.
- No source showed a publication or last-commit date. Every claim is `pub_date: unknown`, so it may be stale under the 6 month rule.
- No store domain was fetched. No source code file was read, only READMEs and listing pages.

Classes: `repo-readme` (public scraper, self-described), `vendor-claim` (commercial scraper), `search-snippet`.

## Findings

### Platform and data shape

1. claim: A public Peru price tracker reads Falabella, Sodimac and Tottus with one shared adapter (`adapters/falabella_nextjs.py`) over the `__NEXT_DATA__` JSON. It says Tottus reuses the adapter "sin ningún cambio" because it is the same group and platform.
   - source: https://github.com/El-Seve/Price_Tracker
   - publisher: El-Seve (GitHub)
   - pub_date: unknown
   - confidence: medium
   - class: repo-readme

2. claim: A Peru scraper for falabella.com.pe reads products from `props.pageProps.results` and pagination from `props.pageProps.pagination` (default `perPage` 48). Its fallback looks for objects with `displayName` plus `productId` or `skuId`. It documents no `/s/browse` route, JSON endpoint, query parameters or custom headers.
   - source: https://raw.githubusercontent.com/felix-pastorc/falabella-catalog-etl/main/README.md
   - publisher: felix-pastorc (GitHub)
   - pub_date: unknown
   - confidence: medium
   - class: repo-readme

3. claim: Product and category IDs are per country. A Chilean ID does not resolve on the Colombian or Peruvian storefront. Rows carry `id`, `skuId`, `offering_id`, `product_id`, `sku_id`. This says nothing about sharing across Falabella, Sodimac and Tottus.
   - source: https://apify.com/abotapi/falabella-marketplace-scraper
   - publisher: abotapi (Apify)
   - pub_date: unknown
   - confidence: medium
   - class: vendor-claim

4. claim: Category pages have URLs of the form `falabella.com/falabella-cl/category/{categoryId}/{slug}` (Chile example), and an actor crawls a category by that ID.
   - source: https://apify.com/crawlerbros/falabella-scraper
   - publisher: crawlerbros (Apify)
   - pub_date: unknown
   - confidence: low
   - class: search-snippet

5. claim: The El-Seve tracker finds marketplace sellers while crawling a category, then downloads each seller's catalog separately. The real seller slug comes from the "Vendido por" link on a product page. A guessed slug returned nothing. One category can hold 80+ sellers.
   - source: https://github.com/El-Seve/Price_Tracker
   - publisher: El-Seve (GitHub)
   - pub_date: unknown
   - confidence: medium
   - class: repo-readme

6. claim: A Chile-focused project says Tottus search returns the Falabella catalog, not the Tottus one, while Sodimac reads fine. Not confirmed for Peru, and the repository page returned 404 when fetched.
   - source: https://github.com/javier26x/busquedastiendas
   - publisher: javier26x (GitHub)
   - pub_date: unknown
   - confidence: low
   - class: search-snippet (Chile)

7. claim: Falabella unified the brands on falabella.com (marketplace live in Peru August 2022) and in 2023 announced that Sodimac and Tottus sites would be separated again. Whether and how this was completed is not confirmed.
   - sources: https://forbes.cl/negocios/2022-08-16/falabella-com-llego-a-peru-y-busca-posicionarse-como-el-marketplace-lider-de-sudamerica/ ; https://dii.uchile.cl/wp-content/uploads/2023/10/03-EL-MERCURIO-INVERSIONES-Las-dudas-del-mercado-en-torno-al-reordenamiento-de-Falabella.pdf
   - publisher: Forbes Chile; El Mercurio Inversiones
   - pub_date: 2022-08-16; 2023-10 (from URL). Stale.
   - confidence: low
   - class: search-snippet

### Bot protection

8. claim: falabella.com "sometimes answers with a small 'Access denied' page", and product pages are "frequently answered with a verification page". No protection vendor is named. The actor defaults to a residential proxy in the market's country. For Peru, only datacenter connections have been seen refused. It reads pages one at a time.
   - source: https://apify.com/abotapi/falabella-marketplace-scraper
   - publisher: abotapi (Apify)
   - pub_date: unknown
   - confidence: medium-low (vendor has an interest in selling proxy use)
   - class: vendor-claim (Chile, Colombia, Peru)

9. claim: The Peru scraper uses Playwright, loads page 1 with `page.goto`, then fetches later pages with in-page `fetch()` and falls back to `goto` when no `__NEXT_DATA__` comes back. It has a visible mode for manual verification. It names no protection vendor.
   - source: https://raw.githubusercontent.com/felix-pastorc/falabella-catalog-etl/main/README.md
   - publisher: felix-pastorc (GitHub)
   - pub_date: unknown
   - confidence: medium
   - class: repo-readme

10. claim: The El-Seve README documents blocking for other retailers (Akamai on Samsung, Cloudflare on Ripley and Movistar, IP reputation on Bitel) and none for Falabella, Sodimac or Tottus. Absence in a README is weak evidence.
    - source: https://github.com/El-Seve/Price_Tracker
    - publisher: El-Seve (GitHub)
    - pub_date: unknown
    - confidence: low
    - class: repo-readme

### Rate limits and conditional requests

11. claim: No published rate limit was found. One scraper waits a random 1800 to 3400 ms between pages by default, retries up to 3 times with backoff on 429 (5 s x attempt plus jitter) and on 5xx or network errors (2.5 s x attempt), and aborts a request after 25 s. Handling 429 in code does not prove the site sends it.
    - source: https://raw.githubusercontent.com/felix-pastorc/falabella-catalog-etl/main/README.md
    - publisher: felix-pastorc (GitHub)
    - pub_date: unknown
    - confidence: medium (for the client settings, not the site's limit)
    - class: repo-readme

12. claim: The El-Seve tracker caps concurrency at 8 downloads and advises not re-fetching a category every minute. It gives no delay values.
    - source: https://github.com/El-Seve/Price_Tracker
    - publisher: El-Seve (GitHub)
    - pub_date: unknown
    - confidence: medium
    - class: repo-readme

## Leads worth chasing

- https://github.com/El-Seve/Price_Tracker : read `adapters/falabella_nextjs.py` and `run.py` (URLs, fields, price keys, headers, last commit).
- https://github.com/jeanpaulapazamendoza-commits/webscraping : daily Tottus Peru scraper via `__NEXT_DATA__` across 77 categories (search snippet). Daily running suggests where it runs and whether it gets blocked.
- https://github.com/bramireza/tu-mejor-precio : Peru price comparer that includes Tottus and Sodimac.
- https://apify.com/polyglot-data/falabella-scraper : Chile, Peru, Colombia actor; may describe blocking and changes.
- https://github.com/jaraiudigital/WebScrapingFalabella : Colombia, `__NEXT_DATA__` with `ld+json` fallback.
- Live test by the lead: response headers (`server`, `cf-ray`, `etag`, `cache-control`), plain httpx from the deployment IP, and the same SKU on the three domains.

## Looked for and not found (unverified)

- Any internal JSON listing endpoint (`/s/browse/...` or other), its parameters or required headers.
- Which bot protection vendor fronts the three sites (Cloudflare, Akamai, other).
- What triggers blocking by request rate. Only IP type has a vendor claim.
- ETag or conditional request support. One general search, nothing specific.
- Observed or published rate limits.
- Whether SKU or product IDs are shared across Falabella, Sodimac and Tottus.
- Dated reports of breakage and fixes on these three sites.
- GitHub code and issue search: the `gh` CLI is not available in this environment, so GitHub was reached only through web search and direct page fetches.
