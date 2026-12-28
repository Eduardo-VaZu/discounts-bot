# Tottus site contract

Observed live on 2026-12-22, anonymous requests, from the development machine. Undocumented by the store: it can change without notice. Base URL `https://www.tottus.com.pe`. Every page carries its data as JSON in `<script id="__NEXT_DATA__">`, under `props.pageProps`.

## Departments

- Home `/tottus-pe`: `serverData.headerData.sisNavigationMenu.entry.categories[]`, 33 entries. `item_url` is a string or `{href}`, a `/tottus-pe/lista/{CATG id}/{slug}` URL. One redirected to its new slug.
- Walk `Marca Tottus` (`CATG16067`) last: its products also belong to other departments.
- Department label: the last entry of the listing's `breadCrumbData[]`.
- Some category URLs redirect to the home page (seen on `CATG10129`); a page with no `results` and no `pagination` is not a listing.
- 19,324 items summed over departments (overlaps included), largest 1,545, so about 420 pages.

## Listing page

- `results[]`, `pagination {count, perPage: 48, currentPage}`. `?page=N` from 1; a page past the last redirects to `/tottus-pe/noResult`.
- The first page holds 56 items, and pages overlap: drop repeated skus.
- In the default order (`_score`) the overlap hides products (2026-12-23): Belleza 278 of 341 distinct, Abarrotes 651 of 890. With `sortBy=derived.currentPrice,asc`: 337 and 800. The walk uses it.
- One entry is one product with a `variants` list; in Vestuario the `skuId` shown (the colour) changes between sort orders.
- Each round re-reads at most 300 open offers the walk did not see, in turn.
- Item: `productId`, `skuId`, `displayName`, `url`, `mediaUrls[]`, `prices[]`, `sellerId` (`TOTTUS_PERU` in the samples), `availability` (shipping labels only, no stock flag).
- Price entry: `{type, price: [string], crossed}`. Types seen: `internetPrice` (current), `normalPrice` (crossed, before discount). Falabella platform also uses `eventPrice` (current) and `cmrPrice` (store card). Thousands take a comma: `"21,300"`.

## Product page (re-read)

- `/tottus-pe/articulo/{productId}/x/{skuId}`: the slug is not checked and `skuId` selects the variant. `/tottus-pe/product/...` does not work on this domain.
- `productData`: `id`, `name`, `slug`, `currentVariant`, `variants[]` (`id`, `prices`, `isPurchaseable`, `medias`), `isOutOfStock`, `breadCrumb[]` (leaf first, department last).
- A sold out variant has no `isPurchaseable` (10 of 18 variants on one page).
- Unknown id: HTTP 404.

## Live round, 2026-12-22

- 13,895 unique products, 5,466 at 10% off or more, 17.0 minutes, 434 requests (one 503, retried).
- Re-reading 15 of them: a product listed in several departments got its own department from the product page, not the one the walk saved (2 of 15). Re-read images come from `media.falabella.com`, listing ones from `media.tottus.com.pe`. Both only touch open offers the walk did not see.

## Weight and rules

- About 400 KB on the wire and 2 to 4 MB decoded per page.
- `robots.txt` disallows only `/cgi-bin/`, basket, account, checkout and order paths.
- The discount filter that works on falabella.com.pe redirects to home here.
- No add-to-cart link found: `cart_url` stays empty.
