# Story 2: Serialize publishing

Covers CAP-2 of `../SPEC.md`. Builds on story 1: every offer is now recorded right after it is sent, so a second reader of the records sees them. Today the round (`process_batch` in `backend/src/worker.py`) and `/tema` create, edit and resume (`fill_topic`, which runs as an aiogram task at the same time as `scrape_forever`) each do select, send and record with nothing between them. Both read `sent_offer` and the hourly count before either has recorded, so the same topic can get the same offer twice and go past `max_per_hour`. A `/tema` command during a round is the normal case, since a round is almost always running.

## Behavior

- One lock, `asyncio.Lock`, guards publishing. The round takes it around **select and publish** of a batch, after the batch is saved and its drops are told, and releases it before `end_offers`. `fill_topic` takes it around **backfill and publish**. Whoever holds it has the last word on what was recorded: the next one selects after it finished.
- The round releases the lock between batches, since scraping the next department happens outside it. A `/tema` command therefore waits at most for the batch being published, not for the round.
- Nothing else changes: the selection rules, the cap, the order of the offers, the story 1 recording and refusal limit, the drops to subscribers and the end-of-offer edits do not take the lock.
- A failure inside the lock (an exception from select, send or record) releases it, as `async with` does, so one failed batch cannot freeze `/tema`.

## Data

- A module-level `PUBLISHING = asyncio.Lock()` in `worker.py`, beside the other constants. No new file, no new use case, no schema change, no migration.
- `process_batch` and `fill_topic` keep their signatures.

## Not changing

- `select_for_topic`, `count_since`, `upsert_prices` and the handlers. The cap is still counted from the records, which are now complete when the next reader looks.
- `tell_drops` and `end_offers`: they edit or send messages other than topic offers.
- The window between a send and its record (milliseconds): closing it means reserving the row before sending, which is not worth it for one process.
- Two worker processes: the lock is in memory. The project runs one worker; the database unique index already keeps one row per offer.

## Tests, written first

- Integration, `tests/integration/test_sent_offers.py`, with the real database and the real handlers: a topic with `max_per_hour` 3 and five discounted products already saved; the round's `process_batch` and `fill_topic` for that topic run at once with a notifier that yields (`await asyncio.sleep(0)`) on every send. In total exactly 3 messages go out and no product goes twice. Without the lock both read before either records and 6 go out; the test fails first for that reason.
- Unit, `src/tests/test_worker.py`: while a batch is being published, a `fill_topic` call does not start its backfill until the batch finished (the order of events is recorded by the fakes); an exception raised by a publish releases the lock, and the next `fill_topic` runs.
- `make lint`, `make typecheck`, `make test-unit`, `make test-int`.

## Open decisions, for your review

1. **One lock for all topics, not one per topic.** The round selects all seven topics in one call and publishes them one after another, so a lock per topic would have to be taken before the select for all of them. A single lock is simpler and loses nothing: every message goes to the same chat, whose sends the notifier already spaces 3.5 s apart, so two topics never publish faster in parallel. `SPEC.md` CAP-2 says "serialized per topic"; it becomes "serialized" once you agree.
2. **A `/tema` command can wait for one batch.** A batch of seven topics with 20 offers each is up to about 8 minutes of paced sends. Usually a batch holds a handful of offers and the wait is seconds. The alternative, publishing in parallel and re-checking the records before each send, costs a query per offer and more code. I propose the wait.
3. **The lock lives in the process.** It protects the one worker that runs today. If a second worker is ever run, publishing would need a database lock or a reserved row; that is out of scope here.
