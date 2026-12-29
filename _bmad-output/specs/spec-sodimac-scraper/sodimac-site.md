# Sodimac site contract

Observed live on 2026-12-28, anonymous requests, one at a time with a pause, from the development machine. Undocumented by the store: it can change without notice. Page data is in `__NEXT_DATA__` under `props.pageProps`; item, price entry and `productData` shapes are those of `tottus-site.md`.

## Source

- Read from `https://www.falabella.com.pe`. Sodimac's seller id is `SODIMAC` in filters and pages, `SODIMAC_PERU` in items and offerings.
- `sodimac.com.pe` lists the whole marketplace (29 categories summed to about 450,000 rows). Sold by Sodimac: about 34,000 in those categories.
- Same catalog on both sites: the unfiltered `sodimac.com.pe` page's Sodimac facet matched the filtered `falabella.com.pe` count exactly in 16 of 29 categories and within 4% in 10 more. The three larger gaps (Construcción 3,212 against 2,894, Ventanas 28 against 25, Puertas 499 against 184) are the facet's: it is unreliable (499 of 217 products in Puertas). The filtered listing on `sodimac.com.pe` gave the same count as on `falabella.com.pe` in 3 of 3 (Automotriz 1,594, Construcción 2,894, Puertas 184).
- `falabella.com.pe/robots.txt` disallows only `/cgi-bin/`, basket, account, checkout and order paths.
- `sodimac.com.pe/robots.txt` disallows `sortBy=`, `f.range`, `f.variant`, `f.availability` and `category_paths=`, among others. Its seller filter (`f.derived.variant.sellerId`) is not matched by those rules.

## Departments

- `/falabella-pe/seller/SODIMAC`: the facet named `Categoría` in `facets[]` has `values[] {title, count, url}`. Each `url` carries `f.product.L0_category_paths={id}||{name}`, URL encoded.
- 31 departments, 36,741 products; the department counts sum to 41,055 (overlap), 872 pages. Largest: Decohogar 7,719 (161 pages), Ferretería 5,719. `Especiales` is `CAT010000`.
- The menu of the Sodimac home page has no `item_url` on its departments: the Tottus way of finding them does not work.

## Listing

- `/falabella-pe/seller/SODIMAC?f.product.L0_category_paths=…&sortBy=derived.price.search%2Casc&page=N`. No redirect, 48 items per page, no sponsored items in this order, all `SODIMAC_PERU`.
- These pages have no `breadCrumbData`: the department name is the facet's `title`.
- A page past the last redirects to `/falabella-pe/noResult`.
- `sortBy=derived.currentPrice,asc` (the Tottus walk) redirects to home on a filtered category page.
- `pagination.count` can differ by a few units between requests.

## Page overlap

Distinct products seen in one pass, filtered to Sodimac:

| Department | Default order, falabella | Default order, sodimac.com.pe | By price, falabella category URL |
| --- | --- | --- | --- |
| Tecnología (903) | 663 | 688 | 892 |
| Limpieza (1,071) | 823 | 760 | 1,034 |

On the seller URL by price, Tecnología gave 884 of 902 (98%).

## Link and re-read

- Saved link: `https://www.sodimac.com.pe/sodimac-pe/articulo/{productId}/x/{skuId}`. The slug is not checked; `skuId` selects the variant.
- Re-read: `/falabella-pe/product/{productId}/x/{skuId}`. Both domains answered the same data for 4 of 4 products.
- The variant's seller is `productData.variants[].offerings[].sellerId`.
- `productData.breadCrumb[]` is leaf first; its last entry is `{department} - {subdepartment}` (`Mascotas - Perros`) or the department alone. The category is the part before ` - `.
- Unknown id: HTTP 404. A sold out or removed product was not observed.

## Prices

4,132 Sodimac items from the pages read (not a random sample): types seen `internetPrice`, `normalPrice`, `cmrPrice`; no `eventPrice`. 16% had 10% off or more without the card, another 18% only with it.

## Time and weight

- 1.2 to 3.7 s per request on a reused connection; 2 to 3 MB decoded per page.
- Estimate with the 1 s pause: 872 pages in 34 to 44 minutes, 150 re-reads in 6 to 8.
- Deepest page seen: 161. The platform stops serving somewhere past page 200 (research, 2026-12-22): no department is near it today.
