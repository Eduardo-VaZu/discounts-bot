---
title: 'technical research: Falabella, Sodimac and Tottus (Peru) scrapers'
type: 'technical'
topic: 'Falabella, Sodimac and Tottus (Peru) scrapers'
decision: 'How to add the three stores as StoreScraper, and whether all three are worth it'
source: 'run'
status: complete
preset: 'standard'
validation: 'normal'
created: '2026-12-22'
updated: '2026-12-22'
---

# technical research: Falabella, Sodimac and Tottus (Peru) scrapers

**Decision this research serves:** how to add the three stores, and whether all three are worth it.

## Executive summary

**Add them with one platform scraper over plain `httpx`. No browser.** The three sites embed the same `__NEXT_DATA__` JSON, and `httpx` from the worker image got it from all three [1][2][3][11].

- **Order:** Tottus, then Sodimac, then Falabella.
- **Falabella and Sodimac can be cut down by discount** on falabella.com.pe, which has a discount filter (20% and up) and a seller filter [4][5]. Sodimac's own `robots.txt` forbids those filters on its site [7].
- **Tottus needs a full walk:** the discount filter did not work there [3].
- **Biggest caveat:** all live tests ran from one machine, one sample category per check. A commercial scraper reports refusals of datacenter IPs [13].
- **Marketplace sellers are included in Falabella** (owner decision, 2026-12-22). In the sampled category Falabella itself sold 4 of 39,196 items [5]. Exclude `SODIMAC_PERU` and `TOTTUS_PERU`, which have their own stores.

## 0-1. Platform and access

- Listing data is in `props.pageProps.results` and `.pagination` [1][11]. Product data is in `props.pageProps.productData` [6].
- One public Peru tracker reads all three with a single adapter [12].
- The product ID space is shared at least between Falabella and Sodimac: one product answered on both domains with the same SKU and prices [6].
- No `ETag` was sent. Cloudflare fronts Falabella [1]. No published rate limit was found, and no 429 appeared in the paced tests [1][11].

| | Falabella | Sodimac | Tottus |
| --- | --- | --- | --- |
| Listing | `/falabella-pe/category/{id}/{slug}` | `/sodimac-pe/lista/{id}/{slug}` | `/tottus-pe/lista/{id}/{slug}` |
| Product | `/falabella-pe/product/{productId}` | `/sodimac-pe/articulo/{productId}` | `/tottus-pe/articulo/{productId}` |
| Sample category | 39,196 items [1] | 3,388 items [2] | 842 items [3] |
| `robots.txt` | listings and filters allowed [8] | sort, `f.range`, `f.variant` disallowed [7] | listings and filters allowed [9] |
| Discount filter | works [4] | disallowed [7] | redirects to home [3] |

## 2. Data

- **Price types:** `normalPrice` (before discount), `internetPrice` or `eventPrice` (current), `cmrPrice` (store card only) [1][10]. Use `eventPrice`, else `internetPrice`, else `normalPrice`. Never use `cmrPrice`. Prices are strings with a thousands comma [4].
- **SKU:** `productId` is the product, `skuId` the variant. `/product/{productId}/x/{skuId}` selects the variant; without the SKU another variant was returned [6]. **Save `sku` as `{productId}/{skuId}`** so `scrape_products` can build the URL. This form was tested on Falabella only.
- **Sellers:** `sellerId` is `FALABELLA_PERU`, `SODIMAC_PERU`, `TOTTUS_PERU` or a third party [5].
- **Gone versus failed:** an unknown ID answers 404 [6]. A real removed or sold-out product was not tested; `isPurchaseable` marks availability.
- **Re-reading** costs one product page per SKU. No batch request was found.
- **Cart link:** none found. Leave `cart_url` empty.

## 3. Volume and pacing

- 48 products per page [1][11]. The first page also carries sponsored items, so drop duplicates.
- **Page cap:** page 200 answered, page 209 did not [1]. This looks like a window of about 10,000 items (inference, single observation). Larger categories must be split into subcategories.
- No sort by discount exists [1][2][3].
- **The discount filter counts CMR discounts.** At 30%, 13 of 56 items had no discount without the card [4]. Recompute the discount from the public price.
- The filter starts at 20% (10% redirected) [4]. Using it misses 10-19% discounts and price drops on items below the filter.
- Seller plus discount filter shrinks a lot: Sodimac in the sample went from 1,585 items to 15 at 30% [5].
- Pages weigh 110-390 KB on the wire and 1.2-3.4 MB decoded [1][3][6].

## 4. Rules and risk

- Falabella and Sodimac shopper terms: no clause on bots or automated access matched a text search; both claim intellectual property over site content [14][15]. **Tottus terms were not read.**
- Falabella's **seller** terms forbid sellers from extracting data with bots through the seller system, and forbid intensive extraction [16]. They do not address shoppers.
- No official price feed for Peru was found. The affiliate programme found is Chile only [17].
- This is not legal advice.

## Cross-dimension insights

- Access rules and volume point the same way: falabella.com.pe allows the filters that make a round cheap, for products of all three sellers [5][8]. Whether it lists Sodimac's whole catalog is **not verified**.
- Reading Sodimac through Falabella respects Falabella's `robots.txt`, but sidesteps the filter restriction Sodimac sets on its own site [7]. That is the owner's call.

## Contrary evidence

- A scraper developed for Chile got 403 on HTML product pages with `httpx`, and used the JSON API `/s/browse/v3/product/cl` [10]. In Peru, `httpx` got 200 here [11].
- A commercial scraper reports "Access denied" and verification pages, and for Peru refusals of datacenter connections [13]. Vendor claim, undated.

No red-team pass ran (off in this preset).

## Recommendations

| Store | Verdict | How | Confidence |
| --- | --- | --- | --- |
| Tottus | Add first | Own domain, full walk of category listings | Medium: two categories sampled, one redirected |
| Sodimac | Add second | falabella.com.pe with `sellerId=SODIMAC` and discount filter; fallback: own `/lista/` pages with `page=` only | Low until completeness is tested |
| Falabella | Add third | falabella.com.pe, all sellers except Sodimac and Tottus, with discount filter, split by subcategory | Medium, one category sampled |

For the architecture: one `FalabellaScraper(StoreScraper)` parametrised by store (domain, seller, listing path, filter or not), listed three times in `STORES`, one request at a time **per host** (two stores on falabella.com.pe must not run in parallel against it).

## Open questions

1. Does falabella.com.pe list Sodimac's full catalog? Compare the same category's counts on both sites.
2. Do the deployment server's requests pass? Run the same requests from that IP.
3. How long does a Falabella round take with marketplace sellers included? Measure per subcategory.
4. Tottus: which category URLs redirect, and does a discount facet exist under another name?
5. Tottus terms of use.
6. Real removed and sold-out products: what do they answer?

## Sources

All accessed 2026-12-22. "Live" means observed in this run (see `digests/live-r1-lead.md`).

| [n] | Supports | Publisher | Pub date | Confidence |
| --- | --- | --- | --- | --- |
| [1] | Listing data, counts, page cap, headers | [Falabella listing, live](https://www.falabella.com.pe/falabella-pe/category/CATG11944/Automotriz) | live | medium |
| [2] | Sodimac listing | [Sodimac listing, live](https://www.sodimac.com.pe/sodimac-pe/lista/CATG11966/Audio-y-video-para-autos) | live | medium |
| [3] | Tottus listing, filter redirect | [Tottus listing, live](https://www.tottus.com.pe/tottus-pe/lista/CATG16051/Limpieza) | live | medium |
| [4] | Discount filter | [Falabella filtered listing, live](https://www.falabella.com.pe/falabella-pe/category/CATG11944/Automotriz?f.range.derived.variant.discount=30%25+dcto+y+m%C3%A1s) | live | medium |
| [5] | Seller filter | [Falabella seller listing, live](https://www.falabella.com.pe/falabella-pe/category/CATG11944/Automotriz?f.derived.variant.sellerId=SODIMAC) | live | medium |
| [6] | Product pages, variants, shared ID, 404 | [Falabella product, live](https://www.falabella.com.pe/falabella-pe/product/156597323) | live | medium |
| [7] | Sodimac restrictions | [Sodimac robots.txt](https://www.sodimac.com.pe/robots.txt) | 2026-10 | high |
| [8] | Falabella rules | [Falabella robots.txt](https://www.falabella.com.pe/robots.txt) | live | high |
| [9] | Tottus rules | [Tottus robots.txt](https://www.tottus.com.pe/robots.txt) | live | high |
| [10] | Price choice, Chile 403 and JSON API | [Tokosan price_tracker PR 20](https://github.com/Tokosan/price_tracker/pull/20) | 2026-10 | medium |
| [11] | 48 per page, `results`/`pagination`, httpx | [felix-pastorc ETL README](https://raw.githubusercontent.com/felix-pastorc/falabella-catalog-etl/main/README.md) and live httpx test | undated | medium |
| [12] | One adapter for three stores | [El-Seve Price_Tracker](https://github.com/El-Seve/Price_Tracker) | undated | medium |
| [13] | Refusals and verification pages | [abotapi on Apify](https://apify.com/abotapi/falabella-marketplace-scraper) | undated | low |
| [14] | Falabella terms | [Falabella terms](https://www.falabella.com.pe/falabella-pe/page/terminos-y-condiciones) | undated | medium |
| [15] | Sodimac terms | [Sodimac terms](https://www.sodimac.com.pe/sodimac-pe/content/terminos-y-condiciones) | undated | medium |
| [16] | Seller terms on bots | [Falabella seller terms PDF](https://comunicacion.falabella.com/TyC/2022/20221021-Terminos-Condiciones-Falabella.com.pdf) | 2022-10 | medium |
| [17] | Affiliate programme | [Creators F](https://creators.falabella.com/publishers) | undated | medium |

## Staleness map

| Claims | Re-check from |
| --- | --- |
| Live site behaviour: data shape, filters, page cap | 2027-01 |
| robots.txt and terms; third-party scraper reports | 2027-04 |

Earliest re-check: January 2027. Ledger: 4 verified, 4 unverified, 1 disputed.
