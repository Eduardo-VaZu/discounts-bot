---
id: SPEC-audit-hardening
companions: []
sources: []
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents listed in frontmatter are for traceability — consult them only if you need narrative rationale or prose color this contract intentionally omits.

# Audit hardening: delivery, rounds, offer lifecycle, bot input and ops

## Why

A pain to solve. The bot now scrapes three stores and publishes about 100 offers an hour to Telegram topics, and a three-agent audit (checked against code and the database on 2026-12-17) found places where it duplicates offers, stalls, leaves dead offers live, or can be abused. The worker runs on a laptop that restarts and sleeps, so every one of these is likely to happen, not just possible. This spec fixes what was verified and nothing else.

## Capabilities

- **CAP-1**
  - **intent:** An offer is recorded as delivered right after Telegram accepts it, and a topic that refuses 3 sends in a row is skipped for the rest of its batch, so a restart or a dead topic never causes duplicates or a stalled round.
  - **success:** An integration test with the real database and a notifier that fails on the second offer of three records exactly the first, and the next selection returns the other two. A test with a topic whose every send fails shows the batch stops after the third refusal and costs three paced sends, not twenty; one refused offer between accepted ones does not stop the batch.

- **CAP-2**
  - **intent:** Publishing is serialized per topic, so the round and `/tema` create, edit and resume never publish the same offer twice or go past `max_per_hour`.
  - **success:** A test that runs the round's publish and `fill_topic` for the same topic at once, with a quota of 3 and 5 candidates, sends 3 messages in total and no product twice.

- **CAP-3**
  - **intent:** A failing batch or a malformed store listing costs that batch or listing only, and a rate-limited or erroring store is retried with backoff before it is given up.
  - **success:** A test where `process_batch` raises on the first batch of a store shows the next batches, the next stores and the re-read still run, and the failure is logged with its count. A saved response with one listing that breaks `ScrapedProduct` (empty name) yields the other products of its page. A 429 or 503 followed by a 200 is retried after a pause that honours `Retry-After`, and several in a row end that store's round.

- **CAP-4**
  - **intent:** A stuck round is visible: it has a time limit, the healthcheck reflects the last completed round, and each round logs its stores, durations, products read, offers sent and refused.
  - **success:** A round that hangs is cancelled after its limit and logged, and the next one starts. The container turns unhealthy when no round finished within twice the interval plus that limit. One log line per store and one per round carry seconds, products, price changes, offers sent and refused; httpx request lines no longer fill the log at INFO.

- **CAP-5**
  - **intent:** The offer lifecycle closes: an ended offer can be published again when its product returns to the price, an offer ends when its product is gone, and an offer is marked ended only once its Telegram message was edited.
  - **success:** Tests with the real database: a product published at 50, risen to 51 and back to 50 is selected again; an open offer whose product is missing from 3 consecutive re-reads ends and its message is edited, and one miss followed by a hit resets the count; an edit that Telegram refuses leaves the offer open and it is retried the next round.

- **CAP-6**
  - **intent:** Bot commands handle input the way users mean it: `/buscar` treats `%` and `_` literally, a category button lists what its count says, and callback data and messages stay inside Telegram's limits.
  - **success:** `/buscar 100%` matches names containing `100%`, not `100` plus anything. The button of a department listed with 7,354 products opens a list of those 7,354, not 13,464. `excel_keyboard` with 30 emoji does not raise, and `/temas` with 20 topics is sent as several messages under 4,096 characters.

- **CAP-7**
  - **intent:** `/excel` finishes in seconds for the largest export and never cuts the sheet short without saying so.
  - **success:** Building 100,000 rows takes under 10 s and under 100 MB of added memory in the container. An export with more rows than the limit says so in its caption or splits into several sheets; only one `/excel` per chat runs at a time.

- **CAP-8**
  - **intent:** The worker restarts by itself, shuts down cleanly, keeps the database off the network, and the data can be backed up and restored; `make clean` no longer deletes it unasked.
  - **success:** `docker inspect` shows a restart policy and `init` on the worker; killing the process restarts it, and `docker stop` ends it in under 10 s without SIGKILL. The database port is bound to `127.0.0.1`. `make backup` writes a dump and `make restore` loads it into an empty database; `make clean` asks for confirmation. CI builds the `prod` and `migration` Docker targets.

- **CAP-10**
  - **intent:** The bot answers only the chats listed in `TELEGRAM_CHAT_IDS`; an empty list answers nobody and the worker warns at startup.
  - **success:** With an empty list a `/start`, `/buscar` and `/excel` get no answer and no subscriber is saved; with a list, only those chats are answered. The startup log carries one warning line when the list is empty.

- **CAP-9**
  - **intent:** Software licenses stay out of the offers even when a seller files them under another category, and the docs tell the truth about the stack.
  - **success:** A product named "Licencia Microsoft SQL Server" or "Antivirus ESET" in `Memorias USB y Discos Duros` is in no topic. `CLAUDE.md`, both READMEs and the `backend-structure` skill no longer name FastAPI or selectolax, list the three stores and all bot commands, and `deferred-work.md` item 1 is closed.

## Constraints

- Every behaviour change starts with a failing test (`ub-mode`). The worker tests that fake every handler are not proof for CAP-1, CAP-2 and CAP-5: those need an integration test against the real database.
- No schema change except the miss counter CAP-5 needs on `sent_offer`; it goes through the `migrations` skill: generate, read, apply, `make migration-check`.
- The worker runs on a laptop that sleeps: no fix may assume continuous uptime or a clock that keeps counting through suspension.
- Scrape politely: backoff and retries slow the walk down, never speed it up or add parallel requests to one store.
- `.claude/settings*.json` and `.claude/hooks/` are edited by the user by hand; a story that needs them says so instead of editing them.

## Non-goals

- No new features: no price history, no new commands, no new stores, no change to topics' ranges or to the message format.
- No fix for the hourly quota fairness between stores until it is measured (open question below).
- No change to `UnitOfWork`: its join-an-open-transaction weakness is latent, since every call opens its own session today.
- No `pg_trgm` index for `/buscar`: the queries take under 100 ms on 365k rows.
- No cross-store merge of the same marketplace product, and no rewrite of the pacing into one message per batch.

## Success signal

Restarting the worker in the middle of a publishing round, deleting a topic's thread in Telegram, and returning a 429 from a store each leave the next round finishing on time with no duplicate message, and `docker compose ps` shows the worker restarting by itself. A user's `/buscar 100%`, a department button and `/excel` return what they asked for.

## Assumptions

- The audit's findings that were not re-verified by the lead (backoff gaps, healthcheck behaviour, Docker inspect values, the Excel timings and the `/categorias` counts) are taken as the agents measured them; each story re-checks its own finding before changing code.
- Both new stores did publish in round 2 (81 Oechsle and 38 Promart offers in 30 minutes), so quota starvation is treated as unproven.
- The owner's `.env` already lists the chats that must keep working, since CAP-10 rejects everyone when `TELEGRAM_CHAT_IDS` is empty (the deploy step of story 6 says to check it; `.env` is never read here).
- A dead Telegram topic is handled by skipping it for the rest of its batch and logging once; disabling it after repeated failures is left out until the owner decides.

## Open Questions

- `tell_drops` sends up to 8 drops per batch to every subscriber in series: cap it per round now, or wait until subscribers grow?
- Does Plaza Vea starve Oechsle and Promart of the hourly quota? Measure over several rounds before changing the order of stores.
