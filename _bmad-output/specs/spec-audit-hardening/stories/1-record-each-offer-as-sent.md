# Story 1: Record each offer as sent and stop a refused topic's batch

Covers CAP-1 of `../SPEC.md`. Today `publish_topic_offers` (`backend/src/worker.py`) sends every offer of a topic's batch and records them all in one `mark_offers_published` call at the end, so anything that interrupts the batch (a restart, a laptop suspension, a database error) leaves sent messages unrecorded and the next round sends them again. It also never gives up on a topic that refuses: a deleted thread costs one paced send (3.5 s) per offer, up to 20 per batch, in every batch of the round.

## Behavior

- After Telegram accepts an offer, that offer is recorded at once: one `MarkOffersPublishedCommand` per sent offer, with its `message_id`, `block` and `position`. There is no final call for the batch.
- When a send is refused (`send_offer` returns `None`), the offer stays unrecorded, exactly as today, so the next selection picks it again.
- After **3 consecutive refusals** inside one batch, the topic's remaining offers are not sent in that batch. One warning line says which topic (chat and thread) stopped and how many offers it left out. A success resets the count, so one offer that Telegram will never accept (for example a rejected text) costs at most 2 sends before the rest go out.
- The allowed-chat filter, the pacing in the notifier, `tell_drops` and the order of the offers are unchanged.
- If recording fails (database error), the exception propagates as today; story 3 decides what a failing batch costs the round. What is already recorded stays recorded.

## Data

- No schema change, no migration, no new use case. `MarkOffersPublishedHandler` and `upsert_prices` already take any number of prices; the worker just calls them with one.
- `publish_topic_offers` keeps its signature. A small named constant (`REFUSALS_BEFORE_SKIP = 3`) holds the threshold, beside `DROPS_SHOWN`.

## Not changing

- The notifier adapter, its pacing and its error handling (`TelegramNotifierAdapter`).
- `select_for_topic`, the hourly cap and the hourly report.
- `tell_drops`: a chat that cannot be reached already gets one try, not the rest of the batch.
- Remembering a refusing topic across batches: that is open decision 1.

## Tests, written first

- Unit, `src/tests/test_worker.py`: the notifier delivers 3 offers, so 3 commands of one price each are recorded, each with its own `message_id` and `block`. The existing tests that read `marked[0].prices` as one list are updated to read the commands in order.
- Unit: a notifier that refuses the second of three offers records the first and the third, and the second stays unrecorded.
- Unit: a notifier that refuses every send, with 5 offers, makes exactly 3 sends and records nothing; a notifier that refuses twice and then accepts sends all 5 and records 3.
- Integration, `tests/integration/test_sent_offers.py`, with the real database and the real mark handler: a notifier that fails with an exception on the third of three offers leaves the first two as `sent_offer` rows, and `select_topic_offers` then returns only the third. This is the proof for the restart case that the fake-handler tests cannot give.
- `make lint`, `make typecheck`, `make test-unit`, `make test-int`.

## Open decisions, for your review

1. **A refusing topic is skipped per batch, not per round.** With 3 refusals a batch, a dead topic still costs 3 paced sends (about 10 s) in each of the roughly 100 batches of a round, about 17 minutes. Remembering the topic for the rest of the round needs a small set passed from `scrape_round` into `process_batch` and brings that to one try per round. I propose doing it per batch now and the per-round memory only if the log shows a dead topic in practice; it is a few lines more if you want it here.
2. **Three consecutive refusals, not one.** The notifier returns `None` for any Telegram error, so the worker cannot tell a dead thread from one offer with a bad text. Stopping at the first refusal would let one such offer, always first by discount, block its whole topic in every batch. Three is a judgement call and a named constant. CAP-1 in `SPEC.md` says "skipped for the rest of its batch" and is updated to "after 3 consecutive refusals" once you agree.
3. **One database transaction per offer.** At most 20 offers a topic a batch and about 7 topics, so at most about 140 small commits a batch. It costs milliseconds next to the 3.5 s each send waits. Batching 5 at a time would still lose up to 4 on a restart, so I propose one.
