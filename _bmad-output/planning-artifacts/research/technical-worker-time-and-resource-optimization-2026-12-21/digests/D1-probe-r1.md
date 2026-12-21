# D1 first-hand probe (lead, 2026-12-21 ~21:18 GMT)

Two GET requests to a public endpoint of one store (promart.pe), headers only, body discarded. Class: other. Scope: ONE store, legacy catalog search, at one moment. Not generalised to oechsle/plazavea.

- `GET /api/catalog_system/pub/products/search?_from=0&_to=0` -> `HTTP/2 206`, `cache-control: public,max-age=0,s-maxage=300`, `etag: "..."`, `resources: 0-0/287849`, via CloudFront, `x-vtex-cache-status-janus-apicache: EXPIRED`, `x-vtex-apicache-time: 300`.
- `GET ...?_from=0&_to=49&O=OrderByBestDiscountDESC` with `Accept-Encoding: gzip, br` -> `HTTP/2 206`, `content-encoding: gzip`, `etag`, same cache-control.
- Replay same URL with `If-None-Match: <etag>` -> `HTTP/2 304`, `x-vtex-cache-status-janus-apicache: HIT`.

Reads: server negotiates HTTP/2 and gzip; legacy search answers conditional requests with 304 (saves body bytes, still one request); CDN/api cache TTL 300 s, so re-reading the same page more often than every 5 min can return the cached copy.
Not tested: oechsle, plazavea, realplaza; whether ETag changes when only a price in the page changes (only that case matters); behavior under repeated load.
