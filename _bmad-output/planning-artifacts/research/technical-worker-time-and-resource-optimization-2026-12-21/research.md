---
title: 'technical research: Time and resource optimization of a Python asyncio scraping worker with a Telegram bot'
type: 'technical'
topic: 'Time and resource optimization of a Python asyncio scraping worker with a Telegram bot'
decision: 'Which time/resource optimizations to apply to the worker (scraping, database, Telegram, containers) and in what order'
source: 'native run'
status: complete
claims_verified: 4
claims_unverified: 24
citation_semantic_check: not run
preset: 'standard'
validation: 'normal'
created: '2026-12-21'
updated: '2026-12-21'
---

# Technical research: optimizing a Python asyncio scraping worker with a Telegram bot

**Decision this research serves:** which time/resource optimizations to apply to the worker (scraping, database, Telegram, containers) and in what order.

## Executive summary

**What the evidence says to do, in order:**

1. **Measure before changing anything.** No baseline exists (round duration split by sleep, network, database and publishing; RAM; write volume). Almost every performance number found comes from another stack (Go, a Rust client, Azure Functions), so none can be taken as a gain for this worker.
2. **Stop rewriting rows that did not change.** PostgreSQL always writes a new physical row version on UPDATE, changed or not, and the dead versions must later be vacuumed [3]. A timestamp-only update can still be HOT if the column is unindexed and the page has room [1][2], but it still leaves a dead tuple per row. Default autovacuum waits for 20% of a table to be dead [9]. This is the best-evidenced database lever (mechanism: high confidence; size of the gain here: unmeasured).
3. **Use conditional requests against the VTEX search endpoints.** A first-hand probe of one store (promart.pe, legacy catalog search) showed HTTP/2, gzip, an `ETag`, and `304` on `If-None-Match`, with `s-maxage=300` [20]. A `304` page can skip parsing and all database work for that page. Open and decisive: whether the ETag changes when only one price on the page changes, and whether the other three stores behave the same.
4. **Treat Telegram's group limit as the likely ceiling for publishing.** The documented cap is 20 messages per minute per group, roughly 1 per second per chat [32]. One message per offer therefore tops out near 1,200 messages per hour per group (arithmetic from [32]). aiogram does not retry on 429 by itself [36].

**Biggest caveats:** no baseline measurement; two-source confirmation exists for only a few claims (claims ledger: 4 verified, 24 unverified); the VTEX Intelligent Search v1 limits and any account of how VTEX stores block scrapers were not obtained.

**Defer (weak or no evidence for this workload):** uvloop (single-digit, confounded gains in the one benchmark found [47]), HTTP/2 multiplexing for sequential requests [24][25], faster JSON parsers [26], webhooks instead of long polling [39], COPY/UNNEST bulk paths (benchmarks are on other stacks [11][12][13]).

## D1. Scraping and HTTP layer

**Request volume against VTEX.**
- The legacy catalog search returns at most 2,500 results per query, in pages of 50 [18] (high). VTEX Intelligent Search v1 (released 2026-07-08) adds `Cache-Control` headers on most endpoints, so CDN caching applies on public channels, and a `GET /products` endpoint documented as lower latency with better cache-hit rates, without figures [17] (high for the statement, no performance number). VTEX says the legacy Intelligent Search endpoints "will be deprecated in a future announcement" [17]; the legacy `catalog_system/pub/products/search` is listed without a deprecation marking (snippet only, medium-low).
- **First-hand probe (this run, one store, one moment):** the legacy search on promart.pe answered over HTTP/2 with gzip, `cache-control: public,max-age=0,s-maxage=300`, an `etag`, and `304` for a replay with `If-None-Match` [20] (verified for that store; not tested on the other VTEX stores or on RealPlaza). The 304 saves the body, not the request. The 300-second cache TTL means a page re-read more often than every 5 minutes can return the same cached copy.
- No VTEX page read documents ETag or 304 behavior for search [17] (absence of evidence); the probe is the only evidence either way.
- There is no public price-change feed: VTEX's catalog change notification stopped carrying price and inventory changes from 2023-09; price notifications need seller credentials [21] (medium-high, snippet only).
- VTEX's rate-limit guide gives no numbers for public search; it recommends exponential backoff, caching and prioritisation [19] (high).

**Change detection by other means.** Sitemap `lastmod` is a weak signal: Bing measured 79% of sitemaps correct, 18% incorrect, 3% partial [22], and a 2025 paper measured average precision below 0.2 and recall below 0.5 on real sitemap signals [23] (two independent sources; high for "weak", generic web data rather than e-commerce).

**HTTP client and parsing.**
- httpx's HTTP/2 is off by default and "typically more useful in async code" with many concurrent requests [24]; a maintainer said it is not inherently faster and network latency dominates, with one user measuring it slower on the sync client [25] (medium, a 2021 anecdote). For one request at a time per store, the gain is likely small (inference, unsourced). The probe shows the store negotiates h2 [20].
- JSON decoding of ~25 MB: stdlib 420 ms, orjson 280 ms, msgspec 90 ms [26] (medium; old, one dataset). Against a 0.5 s pause plus network latency per page this is a minor lever (inference).
- **Library status risk:** httpx 0.29.0 was released 2026-11-26 (Python >=3.10, classifiers 3.10 to 3.14, not 3.15) after a two-year gap since 0.28.1 [28][29] (high). Pydantic maintains a fork, `httpx2` (same API as 0.28.1, 2.18.1 on 2026-12-07, classifiers up to 3.15) [30][31] (high for versions; the motivation for the fork is not stated on pages read). No evidence either way that httpx 0.28.1 is tested on Python 3.15.

**Polite concurrency.** Scrapy's AutoThrottle is the clearest documented adaptive scheme: target delay = latency / target concurrency, new delay = mean of old and target, clamped, never lowered by non-200 responses [27] (high, as documentation of one framework). No source establishes that a specific per-host concurrency (such as 2-4) is safe for VTEX stores, and no account of VTEX block triggers was found.

## D2. Database write path

- **Unchanged rows are not free.** PostgreSQL "always performs a physical row update regardless of whether or not the data has changed"; redundant updates cost time and "space in dead rows that will eventually have to be vacuumed" [3] (high).
- **HOT updates** need no indexed column changed and room on the same page; then no new index entries are written and in-page cleanup needs no extra WAL [1][2] (verified: PostgreSQL 19 docs and Adyen, independent). A timestamp-only update qualifies only if that column is unindexed (inference from [1]); check `n_tup_hot_upd` against `n_tup_upd` in `pg_stat_all_tables` [1]. Adyen reports fillfactor 85 instead of 100 raised the HOT share from 63.9% to 92.2% and cut cluster WAL ~10% [2] (medium; uncontrolled, one company, 2022).
- **Skipping no-op writes:** `suppress_redundant_updates_trigger` exists but costs "small but non-trivial time for each record" and the docs warn that client-side detection "is not always easy" and "can be error-prone" [3]. `INSERT ... ON CONFLICT DO UPDATE ... WHERE` can compare the existing row with `excluded`, but conflicting rows are still locked [4] (high). No measurement of the gain from either was found.
- **Bulk paths.** SQLAlchemy ORM bulk UPDATE by primary key is `session.execute(update(Model), [dicts])` through executemany; `insertmanyvalues` batches INSERT with a default page size of 1000 [5][6] (high). psycopg 3's `executemany()` uses pipeline mode internally since 3.1; the documented gain is large on high-latency links and shrinks on a local database [7] (high). Benchmarks on other stacks: Go/pgx on a local socket, 100k rows: row-by-row ~5 s, multi-row VALUES 0.64 s, UNNEST upsert 0.70 s, COPY 0.17 s [11]; psycopg 3, 32,500 plain inserts: one by one 3.68 s, executemany 1.24 s, COPY 0.24 s [12]; at batch size 1,000 COPY performed poorly in one benchmark [13] (medium each; none is an upsert with psycopg 3). Whether ORM bulk UPDATE by PK uses pipelined executemany in 2.1 was not established.
- **Version change that matters here:** SQLAlchemy 2.1 runs autoflush on every statement execution, Core statements included [15] (medium; single source for the migration notes). Mixing ORM objects and Core bulk DML in one session may add flushes (inference, test it).
- **Vacuum and tuning.** Autovacuum defaults: scale factor 0.2, threshold 50; per-table overrides via `ALTER TABLE ... SET (autovacuum_vacuum_scale_factor = ...)` [9] (high). At 0.2, a 1M-row table needs ~200k dead tuples before autovacuum starts (arithmetic from [9]). `synchronous_commit=off` risks data loss (window up to 3x `wal_writer_delay`), not corruption, and can be set per transaction [8] (high). Pool defaults: 5 + 10 overflow, `pool_pre_ping` adds a round trip per checkout [14] (high). PostgreSQL 19 (2026-11-19) brings autovacuum scoring and parallel index autovacuum; none of the notes read change HOT or UPDATE behavior [10] (medium; one page).
- **Image choice:** the official image docs say Alpine is a size-first musl variant that may break on libc assumptions, with ICU locale support from PG 15 [16] (high). The same page sets no memory parameters; defaults stay shared_buffers 128MB, work_mem 4MB [56] (high).

## D3. Telegram and aiogram

- **Versions:** aiogram 3.34.0 (2026-11-22) targets Bot API 10.5 [40] (high).
- **Limits (official):** ~1 message/s per chat, 20 messages/min per group, ~30 messages/s bulk [32] (high). Paid broadcast (up to 1000/s at 0.1 Stars per message) exists but its thresholds disagree between sources and are irrelevant for one group [34] (high for existence).
- **Edits are the unknown.** No Telegram statement says whether edits count; grammY cites "20 edits per minute per group" and says it is unofficial [33] (medium; limit unverified). Whether a `sendMediaGroup` album counts as 1 or N messages is not stated anywhere read.
- **Albums cannot carry inline buttons per the documented parameters** (no `reply_markup`) [34] (high for the parameter list); albums return N messages.
- **aiogram 3.34 does not retry on 429**; it raises `TelegramRetryAfter` with `retry_after`, and the documented hook is a client-session middleware [36][37] (high). grammY advises sleeping `retry_after` and sharing one backoff across concurrent requests, which favors a single publishing queue [33] (medium).
- **Less data per message:** photo by file_id (recommended), URL or upload; 10 MB limit; caption up to 1024 characters [35] (high). URL failures ("failed to get HTTP URL content") are common causes of rejected sends (a Q&A thread, low) [35]; savings from file_id reuse are unmeasured.
- **Polling vs webhook:** Telegram says webhooks "may" save CPU and latency depending on usage and need a public TLS endpoint; getUpdates is fine if already working [39] (high). No measured comparison found. aiogram's `start_polling` already requests only the update types with registered handlers (default `allowed_updates=UNSET`) [38] (high).

## D4. Execution and containers

- **Image and compose practice:** uv's guide recommends multi-stage builds with `--no-dev`, `--locked`, a dependency layer with cache mount, and copying only `.venv` to the final image [41]; Docker's production guide says to remove bind mounts for application code and add an override file [42] (both high as guidance; neither gives size or startup numbers). Docker memory-limit semantics are documented [43]; whether non-swarm `docker compose up` enforces `deploy.resources.limits` is not stated officially, and one closed issue reports it applied [43][44] (low, verify with `docker stats`).
- **uvloop:** 0.24.0 (2026-12-08) ships cp315 wheels [45][46] (verified: PyPI and GitHub). The one benchmark found shows +1% to +10% requests/s, with confounded Python versions between runs [47] (medium). Gains for a network-latency-bound scraper are likely small and unproven (inference).
- **Python 3.15** (released 2026-10-09) reverted the incremental GC to generational (the 3.14.0-3.14.4 line shipped it) after memory-pressure reports [48] (high). JIT and free-threading changes are likely irrelevant to an I/O-bound worker (inference).
- **Playwright Chromium:** a client+Chromium process measured ~700 MB headless at 5 s after launch [50] (medium; launch peak, not idle). The documented Docker setup needs `--init` and `--ipc=host`, runs without authentication (do not expose the port), and `connect()` has no default timeout [49][51] (high). Resource blocking by `resource_type` is supported with no published speedup [49] (medium).

## D5. Scheduling patterns

- Classic crawl-scheduling theory (Cho and Garcia-Molina, read through secondary summaries): modelling pages as Poisson processes, a uniform refresh policy beat a proportional one on freshness, because chasing fast-changing pages wastes budget [52] (medium; classic, not e-commerce data). Counting detected changes is a biased change-rate estimator when several changes can occur between visits; online estimators using only changed/unchanged observations exist [53] (medium-high).
- Price-monitoring sources describe hot/warm/cold tiers and interval backoff with promotion on change [54][55] but are teaching or vendor material with unsourced figures ("50-70% fewer requests", "95% of scrapes show no change") (low). Their listed failure modes: restocks missed in the cold tier, missed site-wide price strategy shifts, passive tier during sales, and blacklisting from predictable high-frequency scraping [54] (low).
- No post-mortem of an adaptive price-scraper scheduler with measured results was found, and prices that change in batches at promotion boundaries may violate the Poisson assumption (unevidenced).

## Cross-dimension insights

1. **The conditional request is the lever that crosses dimensions.** If a page returns `304`, parsing, the database lookup and the write for that page can all be skipped, which touches D1 and D2 together. The probe suggests the transport supports it [20]; the open question is ETag semantics (see Open questions).
2. **Telegram, not scraping, may bound the time from price change to alert.** At 20 messages per minute per group [32], a queued publisher serializes behind that cap, so a faster scraper only fills the queue. This needs a measurement of queue wait before acting (inference).
3. **Cache TTL and polling interval interact.** With `s-maxage=300` [20], any per-store interval under 5 minutes re-reads cached copies (one store tested).
4. **Version risk is concentrated in the HTTP client.** httpx's long gap and Python 3.15 classifier absence [28][29], versus a maintained fork with 3.15 classifiers [30], make the client the one dependency worth a compatibility check before other optimizations.

## Contrary evidence

The red-team pass was off for this run (`validation: normal`). No contrary-evidence section is supplied; conclusions above were not adversarially tested.

## Recommendations

Ordered by evidence strength and cost; each names its confidence basis.

1. **Instrument first (low cost, enables everything else).** Log per round per store: time in pauses, in HTTP, in parsing, in database, in publish queue wait; count `TelegramRetryAfter` and its `retry_after`; sample `n_tup_upd`, `n_tup_hot_upd`, `n_dead_tup` and autovacuum counts from `pg_stat_all_tables` [1][36]. Basis: no baseline exists; a calibration step (sampling at high frequency then simulating a longer interval) is suggested by one vendor source [54] (low).
2. **Skip writes for unchanged products.** The worker already loads the existing rows in Python; write only rows whose stored fields differ, and update `updated_at` less often or in a separate narrow column/table. Basis: PostgreSQL docs on physical updates [3] and HOT [1][2] (high for the mechanism; the gain is unmeasured; the docs warn client-side comparison can be error-prone [3], so cover it with tests). Binds to: architecture constraint (write path), no schema change is required for the first form.
3. **Add conditional GET (`If-None-Match`) per VTEX page and test it.** First verify on all three VTEX stores that the ETag changes when a single listed price changes and stays stable otherwise; if so, skip parse/DB work on 304. Basis: one-store probe [20] (verified for that store only). Without that check the 304 could mean "cached copy" rather than "nothing changed" (the 300 s TTL).
4. **Give the publisher one shared backoff for 429s and measure edits.** Handle `TelegramRetryAfter` in one place (session middleware or the publisher loop) instead of per call [36][33]. Test with 429 logging whether edits and album sends count toward the group cap before redesigning publishing. Basis: official limits [32]; edit counting unofficial [33] (medium).
5. **Replace the fixed 0.5 s pause with an adaptive one only after step 1 shows pauses dominate.** Basis: AutoThrottle documentation [27]; no VTEX-specific evidence of safe rates.
6. **Production Compose profile.** Add a production override that drops the source bind mount and uses a multi-stage `--no-dev` image [41][42]. Basis: official guidance (high); size and startup gains unmeasured.
7. **Decide the httpx question before other changes.** Check 0.28.1 on Python 3.15 in the container, and evaluate `httpx2` or 0.29.0 [28][30]. Basis: PyPI metadata (high).
8. **Defer:** uvloop [47], HTTP/2 [24][25], orjson/msgspec [26], COPY/UNNEST bulk upserts [11][12][13], webhooks [39], adaptive hot/cold tiers [54][55], Playwright tuning [50] (not in use). Each lacks evidence of gain for this workload (low).
9. **Tuning candidates once measured:** per-table autovacuum scale factor [9], `synchronous_commit=off` per transaction for the bulk write if durability of the last few seconds is acceptable [8], fillfactor below 100 only if HOT share is low [2].

## Open questions

| Question | What would answer it |
|---|---|
| Does the VTEX ETag change when only one price on the page changes, and do oechsle and plazavea also return 304? | A few paired requests per store (cheap, polite), comparing ETags across a known price change. |
| What are Intelligent Search v1 limits (count/page maximums, discount sort) and the legacy endpoint's deprecation date? | Read the v1 API reference in a browser; watch VTEX release notes. |
| How do VTEX stores block scrapers (429/403 triggers, WAF)? | Not searched; needs production accounts or gradual live testing. |
| Do edits or albums count toward the 20 messages/min group cap? | Controlled test with 429 logging in a private group. |
| Is a psycopg 3 upsert faster with executemany, UNNEST or COPY + temp table at 250-5000 rows per batch? | A local benchmark on this schema; no published number exists. |
| Does SQLAlchemy 2.1 ORM bulk UPDATE-by-PK pipeline under psycopg? | Read the PostgreSQL dialect section (past offset 200000) or test with query logging. |
| Is httpx 0.28.1 tested on Python 3.15? | Run the test suite in the 3.15 image; check httpx2's changelog. |
| Does `deploy.resources.limits` apply under `docker compose up`? | `docker compose config` and `docker stats`. |

## Source appendix

| # | Supports | Publisher (link) | Published | Accessed | Confidence |
|---|---|---|---|---|---|
| 1 | HOT conditions, `n_tup_hot_upd` | [PostgreSQL docs v19, storage-hot](https://www.postgresql.org/docs/19/storage-hot.html) | 2026-11 | 2026-12-21 | high |
| 2 | HOT write amplification, fillfactor case | [Adyen](https://www.adyen.com/knowledge-hub/postgresql-hot-updates) | 2022-05-10 | 2026-12-21 | medium |
| 3 | Unchanged-row UPDATE, suppress trigger | [PostgreSQL docs, trigger functions](https://www.postgresql.org/docs/current/functions-trigger.html) | undated | 2026-12-21 | high |
| 4 | ON CONFLICT DO UPDATE WHERE | [PostgreSQL docs v19, INSERT](https://www.postgresql.org/docs/current/sql-insert.html) | undated | 2026-12-21 | high |
| 5 | ORM bulk INSERT/UPDATE, upsert | [SQLAlchemy 2.1 docs, DML](https://docs.sqlalchemy.org/en/21/orm/queryguide/dml.html) | 2026 | 2026-12-21 | high |
| 6 | insertmanyvalues page size | [SQLAlchemy 2.1 docs, connections](https://docs.sqlalchemy.org/en/21/core/connections.html) | undated | 2026-12-21 | high |
| 7 | psycopg 3 pipeline / executemany | [psycopg docs](https://psycopg.org/psycopg3/docs/advanced/pipeline.html) | undated | 2026-12-21 | high |
| 8 | synchronous_commit=off | [PostgreSQL docs v19, async commit](https://www.postgresql.org/docs/19/wal-async-commit.html) | 2026-11 | 2026-12-21 | high |
| 9 | Autovacuum defaults and per-table settings | [PostgreSQL docs v19, vacuum config](https://www.postgresql.org/docs/current/runtime-config-vacuum.html) | undated | 2026-12-21 | high |
| 10 | PostgreSQL 19 release notes | [PostgreSQL docs v19](https://www.postgresql.org/docs/19/release-19.html) | 2026-11-19 | 2026-12-21 | medium |
| 11 | Bulk insert/upsert timings (Go/pgx) | [Encore](https://encore.dev/articles/postgres-bulk-insert) | 2026-12-12 | 2026-12-21 | medium |
| 12 | psycopg 3 insert timings | [j-carson](https://j-carson.github.io/2023/04/22/Python-to-Postgres/) | 2023-04-22 | 2026-12-21 | medium |
| 13 | COPY vs INSERT/UNNEST batch ingest | [Tiger Data](https://www.tigerdata.com/blog/benchmarking-postgresql-batch-ingest) | undated | 2026-12-21 | medium |
| 14 | Pool defaults, pre_ping | [SQLAlchemy 2.1 docs, pooling](https://docs.sqlalchemy.org/en/21/core/pooling.html) | 2026 | 2026-12-21 | high |
| 15 | SQLAlchemy 2.1 autoflush change, version | [SQLAlchemy 2.1 migration notes](https://docs.sqlalchemy.org/en/21/changelog/migration_21.html) | 2026-12 | 2026-12-21 | medium |
| 16 | Alpine variant, no memory params | [docker-library postgres README](https://raw.githubusercontent.com/docker-library/docs/master/postgres/README.md) | undated | 2026-12-21 | high |
| 17 | IS v1 caching, `GET /products`, legacy deprecation | [VTEX release note 2026-07-08](https://developers.vtex.com/updates/release-notes/2026-07-08-new-intelligent-search-api-v1) | 2026-07-08 | 2026-12-21 | high |
| 18 | Legacy search 2,500 cap | [VTEX Help Center](https://help.vtex.com/en/known-issues/catalog-search-api-limited-to-2500-results) | undated | 2026-12-21 | high |
| 19 | VTEX rate-limit guidance | [VTEX Developers](https://developers.vtex.com/docs/guides/best-practices-for-avoiding-rate-limit-errors) | undated | 2026-12-21 | high |
| 20 | First-hand probe of promart.pe (ETag, 304, h2, gzip, s-maxage 300) | This run, `digests/D1-probe-r1.md` (one store, one moment) | 2026-12-21 | 2026-12-21 | high (scope: one store) |
| 21 | No public VTEX price-change feed | [VTEX release note 2023-07-07](https://developers.vtex.com/updates/release-notes/2023-07-07-change-in-the-sku-notification-behavior) | 2023-07-07 | 2026-12-21 | medium |
| 22 | Sitemap lastmod accuracy | [Bing Webmaster Blog](https://blogs.bing.com/webmaster/february-2023/The-Importance-of-Setting-the-lastmod-Tag-in-Your-Sitemap) | 2023-02-01 | 2026-12-21 | high |
| 23 | Sitemap change-signal precision/recall; noisy-signal crawl policy | [arXiv 2502.02430](https://arxiv.org/html/2502.02430v1) | 2025-02 | 2026-12-21 | medium |
| 24 | httpx HTTP/2 | [httpx docs](https://www.python-httpx.org/http2/) | undated | 2026-12-21 | high |
| 25 | HTTP/2 not inherently faster | [encode/httpx discussion 1667](https://github.com/encode/httpx/discussions/1667) | 2021-06 | 2026-12-21 | medium |
| 26 | JSON parser timings | [pythonspeed.com](https://pythonspeed.com/articles/faster-python-json-parsing) | 2022-05 | 2026-12-21 | medium |
| 27 | AutoThrottle algorithm | [Scrapy docs](https://docs.scrapy.org/en/latest/topics/autothrottle.html) | undated | 2026-12-21 | high |
| 28 | httpx 0.29.0, classifiers | [PyPI httpx](https://pypi.org/pypi/httpx/json) | 2026-11-26 | 2026-12-21 | high |
| 29 | httpx release notes | [encode/httpx releases](https://github.com/encode/httpx/releases) | 2026-11-26 | 2026-12-21 | high |
| 30 | httpx2 fork versions | [PyPI httpx2](https://pypi.org/pypi/httpx2/json) | 2026-12-07 | 2026-12-21 | high |
| 31 | httpx2 migration differences | [Pydantic docs](https://pydantic.dev/docs/httpx2/get-started/migration/) | undated | 2026-12-21 | high |
| 32 | Telegram limits | [Telegram Bot FAQ](https://core.telegram.org/bots/faq) | undated | 2026-12-21 | high |
| 33 | Unofficial edit limit; shared backoff | [grammY docs](https://grammy.dev/advanced/flood) | undated | 2026-12-21 | medium |
| 34 | sendMediaGroup (no reply_markup), paid broadcast | [Telegram Bot API](https://core.telegram.org/bots/api/methods/sendmediagroup.md) | undated | 2026-12-21 | high |
| 35 | sendPhoto limits, file_id, URL failures | [Telegram Bot API](https://core.telegram.org/bots/api/methods/sendphoto.md) | undated | 2026-12-21 | high |
| 36 | aiogram session middleware, no built-in retry | [aiogram docs](https://docs.aiogram.dev/en/latest/api/session/middleware.html) | undated | 2026-12-21 | high |
| 37 | `TelegramRetryAfter` | [aiogram docs](https://docs.aiogram.dev/en/latest/dispatcher/errors.html) | undated | 2026-12-21 | medium |
| 38 | `start_polling` defaults | [aiogram docs](https://docs.aiogram.dev/en/latest/dispatcher/dispatcher.html) | undated | 2026-12-21 | high |
| 39 | Webhook vs getUpdates | [Telegram webhook guide](https://core.telegram.org/bots/webhooks) | undated | 2026-12-21 | high |
| 40 | aiogram 3.34.0, Bot API 10.5 | [aiogram changelog](https://docs.aiogram.dev/en/latest/changelog.html) | 2026-11-22 | 2026-12-21 | high |
| 41 | uv Docker practice | [Astral uv docs](https://docs.astral.sh/uv/guides/integration/docker/) | undated | 2026-12-21 | high |
| 42 | Compose production guide | [Docker docs](https://docs.docker.com/compose/how-tos/production/) | undated | 2026-12-21 | high |
| 43 | Compose deploy limits spec | [Docker docs](https://docs.docker.com/reference/compose-file/deploy/) | undated | 2026-12-21 | medium |
| 44 | Limits applied without swarm (one report) | [docker/docs#14185](https://github.com/docker/docs/issues/14185) | 2022-11 | 2026-12-21 | low |
| 45 | uvloop 0.24.0 wheels | [PyPI uvloop](https://pypi.org/pypi/uvloop/json) | 2026-12-08 | 2026-12-21 | high |
| 46 | uvloop release notes | [MagicStack uvloop releases](https://github.com/MagicStack/uvloop/releases) | 2026 | 2026-12-21 | high |
| 47 | uvloop benchmark | [Microsoft Tech Community](https://techcommunity.microsoft.com/blog/appsonazureblog/faster-python-on-azure-functions-with-uvloop/4455323) | 2025-12-01 | 2026-12-21 | medium |
| 48 | Python 3.15, GC revert | [python.org What's New 3.15](https://docs.python.org/3.15/whatsnew/3.15.html) | 2026-10 | 2026-12-21 | high |
| 49 | Playwright Docker, resource blocking | [Playwright docs](https://playwright.dev/python/docs/docker) | undated | 2026-12-21 | high |
| 50 | Chromium memory at launch | [datawookie.dev](https://datawookie.dev/blog/2025-06-06-playwright-browser-footprint/) | 2025-06 | 2026-12-21 | medium |
| 51 | `connect()` timeout, version match | [Playwright docs](https://playwright.dev/python/docs/api/class-browsertype) | undated | 2026-12-21 | high |
| 52 | Refresh-policy theory | [Cho and Garcia-Molina (secondary access)](https://ar5iv.arxiv.org/html/1008.0441) | 2000 / 2003 | 2026-12-21 | medium |
| 53 | Change-rate estimators | [arXiv 2004.02167](https://arxiv.org/abs/2004.02167) | 2020-04 | 2026-12-21 | medium |
| 54 | Interval backoff, failure modes | [DEV Community](https://dev.to/sommic/smart-scheduling-how-to-optimize-competitor-price-scraping-to-reduce-costs-19k) | 2026-02 (likely) | 2026-12-21 | low |
| 55 | Hot/warm/cold tier design | [HLD Handbook](https://handbook-hld.pages.dev/curriculum/case-studies/price-tracking/) | 2026-05-11 | 2026-12-21 | low |
| 56 | Postgres default memory params | [PostgreSQL docs, resource config](https://www.postgresql.org/docs/current/runtime-config-resource.html) | undated | 2026-12-21 | high |

## Staleness map

Windows used: version 1 month, performance/failure/other 12 months, pattern 24 months (from the technical pack's freshness bars; "other" mapped to the landscape bar). The version-class claims below are fast-moving: re-check them before acting.

| Claim | Class | Published | Re-check by | Stale today |
|---|---|---|---|---|
| VTEX: no public price-change feed | other | 2023-07 | 2024-07-01 | yes |
| Chromium memory footprint | performance | 2025-06 | 2026-06-01 | yes |
| psycopg 3 executemany pipelining | performance | 2025-06 | 2026-06-01 | yes |
| Sitemap `lastmod` weak signal | performance | 2025-02 | 2026-02-01 | yes |
| VTEX IS v1 caching and legacy deprecation notice | version | 2026-07 | 2026-08-01 | yes |
| Autovacuum defaults (PG 19) | version | 2026-11 | 2026-12-01 | yes |
| uvloop benchmark gain | performance | 2025-12 | 2026-12-01 | yes |
| SQLAlchemy 2.1 autoflush change | version | 2026-12 | 2027-01-01 | no |
| httpx 0.29.0 / httpx2 versions | version | 2026-12 | 2027-01-01 | no |
| uvloop 0.24.0 cp315 wheels | version | 2026-12 | 2027-01-01 | no |
| Adaptive-scheduling failure modes (vendor) | failure | 2026-02 | 2027-02-01 | no |

Earliest re-check date: 2024-07-01 (already past). Next within the next month: 2027-01-01 (httpx, uvloop and SQLAlchemy versions). A Refresh run handles this list.
