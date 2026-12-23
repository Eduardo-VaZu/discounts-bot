# Digest live-r1-lead: live observations (2026-12-22, from the user's machine)

One request at a time, 3 s pause. Python urllib/curl on the host, plus `new_http_client()` (httpx) inside the worker image. No 429 and no challenge page seen. One sample category per check: a behaviour seen once is not a general rule.

- httpx from the worker image: 200 with `__NEXT_DATA__` on one listing and one product page of each store.
- Listing: `props.pageProps.results`, `.pagination {count, perPage 48}`, `.facets`, `.sortOptions`. First page holds 56 items (8 sponsored in Falabella and Sodimac samples). On the wire 110-390 KB; decoded 1.2-3.4 MB.
- Item: productId, skuId, displayName, url, brand, mediaUrls, prices[{type, price:[str], crossed}], sellerId, sellerName, availability, variants, isSponsored. Prices use a thousands comma ("21,300").
- Sorts offered: price asc/desc, brand, rating, recommended. None by discount.
- Falabella, category CATG11944 (Automotriz): 39,196 items. page=50, 150, 200 answer; 209, 210, 250 go to /noResult.
- Falabella discount filter `f.range.derived.variant.discount=N%+dcto+y+más`: 20 -> 26,398; 30 -> 19,779; 40 -> 16,151; 50 -> 10,032; 70 -> 340; 10 -> redirect to home. At 30%, 13 of 56 first-page items had no public discount (CMR-only discount counted); 1 of them sponsored.
- Falabella seller filter `f.derived.variant.sellerId=`: FALABELLA -> 4 items (FALABELLA_PERU); SODIMAC -> 1,585 (SODIMAC_PERU); TOTTUS -> 49 (TOTTUS_PERU). SODIMAC + 30% -> 15.
- Product 156597323 answers on falabella.com.pe/.../product/ and sodimac.com.pe/.../articulo/ with the same skuId and prices.
- URL without slug works: /product/{productId}. Variant: /product/{productId}/x/{skuId} selects that sku; without skuId another variant was selected.
- Product page: `props.pageProps.productData` (id, currentVariant, variants[].prices, isPurchaseable).
- Unknown product id: 404 (/notFound) on Falabella and Tottus.
- No ETag header. Cloudflare in front of Falabella (Server header). Cache-Control: no-cache.
- Tottus: CATG16051 (Limpieza) 842 items. Same discount filter (20, 30, 50) redirects to home. CATG10129 (Abarrotes) listing URL also redirects to home.
- Category sitemap Falabella: 643 category URLs.
- robots.txt: Falabella and Tottus disallow only cart, account, checkout, orders, cgi-bin. Sodimac also disallows `sortBy=`, `No=`, `f.range`, `f.variant`, `f.availability`, `/rest/` paths, among others.
- Shopper terms (page text searched for bot, robot, scraping, crawler, automated access, reproduction): Falabella and Sodimac: no such clause matched; both claim intellectual property over site content. Tottus: terms text not found.
