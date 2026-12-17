# Story 5: Close the offer lifecycle

Covers CAP-5 of `../SPEC.md`. An offer is a `sent_offer` row plus the Telegram message that carries it. Three holes today, all verified in the code:

1. **An ended offer never comes back.** `find_prices` ignores `ended`, and `select_for_topic` republishes only when the price is *below* the stored one. A product published at 50 that rises to 51 (offer ended, message edited) and falls back to 50 is not below 50, so it is never offered again. In the live database 3 of 112 ended offers are at or under their old price now.
2. **An offer whose product is gone never ends.** An offer ends only when a price *rises*. A product that leaves the store, or stops being sold, keeps its offer open for ever.
3. **Ending is not retried.** `EndOffersHandler` flags the rows `ended` and only afterwards does the worker edit the message. If Telegram refuses the edit, the row is already ended and the message keeps showing a dead offer. The trigger is also a price change seen once, so nothing would retry it.

## Behavior

**Republish.** A topic publishes a product again when its price is below the stored one (as today), or when the stored offer is `ended` and the price is at or below the stored one. Published at 50, risen to 51 and still at 51: not selected. Back to 50: selected, the row is replaced and live again (`upsert_prices` already does that, and it now also resets the miss count).

**Ending is decided by the database, after the product is saved.** An open offer (not ended, with a message) must end when its product's saved price is above the offer's price, or when its miss count has reached 3. The query joins `sent_offer` with `product`. `process_batch` calls it for the batch's products after the sync, as today's `rises` check does; and the round calls it once for every open offer after the re-read, which is what retries an edit that failed.

**Mark ended only after the edit.** `EndOffersHandler` no longer flags anything. It returns each message with the ids of its offers and the blocks as they must read once ended. The worker edits the message and, when the edit succeeds, sends a new `MarkOffersEndedCommand(ids)`. A refused edit leaves the offers open, so the next sweep finds them again.

**Gone products.** `scrape_products` yields a `Reread(found, gone)` for each chunk the store answered: `found` as today and `gone` the asked skus of that chunk that the store did not list or lists as not buyable. A chunk that failed yields nothing, so a failing store cannot make every product look gone. After the re-read the round sends one `RecordMissesCommand`: every open offer's product the round read this time (walk or re-read) gets `misses = 0`; every `gone` one gets `misses + 1`. At 3 the offer ends through the same path as a price rise. A miss followed by a hit starts the count over.

**An edit that cannot succeed counts as done.** The Telegram adapter returns `True` when Telegram answers that the message to edit no longer exists (an admin deleted it): nothing is left to edit and retrying would cost a paced call per offer every round. Any other refusal still returns `False`.

## Data

- `sent_offer.misses`: `int`, not null, default 0 (`server_default "0"`). One migration through the `migrations` skill: generate, read it, apply, `make migration-check`.
- `SentOfferRepository`: `find_prices` returns the stored price **and** whether it ended (a small frozen dataclass); `find_open_below` becomes `find_to_end(keys | None)`; `mark_ended` stays; new `record_misses(seen, gone)`.
- New use cases, each in its own folder with command and handler: `mark_offers_ended`, `record_misses`. `end_offers` changes its command: the batch's `(store, sku)` keys, or none for every open offer.
- `StoreScraper.scrape_products` yields `Reread` (in `store_scraper.py`). `scrape_products_all` counts `found` as now and passes `Reread` through.
- A constant `MISSES_BEFORE_END = 3` beside `REFUSALS_BEFORE_SKIP`.

## Not changing

- The hourly cap, topic matching, the notifier's pacing, `publish_topic_offers` and the lock of story 2.
- The re-read window of 7 days: an offer older than that is not re-read, so it can end by price but not by miss. Widening it makes the re-read slower; not worth it before measuring.
- `tell_drops`, the hourly report.

## Tests, written first

- Integration, real database (`tests/integration/test_sent_offers.py`): (a) published at 50, product saved at 51, the end sweep returns the message and leaves the row open until `MarkOffersEnded` runs; then the product at 51 is not selected and the product back at 50 is, and the row is live; (b) a product still at 51 after the offer ended is not selected; (c) an open offer whose misses reach 3 is returned by the sweep, and two misses then a hit leave `misses` 0; (d) a refused edit (the worker test below) leaves `ended` false and the next sweep returns the same message.
- Unit, `src/tests/test_worker.py`: the worker marks ended only the messages whose edit returned `True`; the round passes `gone` and the read products to `RecordMisses`; nothing is counted for a chunk that failed.
- Unit, `test_vtex.py`: a chunk with a missing sku yields it in `gone`; a listing that is not buyable is `gone`; a failed chunk yields no `Reread`.
- Unit, notifier adapter: "message to edit not found" returns `True`, another `TelegramBadRequest` returns `False`.
- `make lint`, `make typecheck`, `make test-unit`, `make test-int`, `make migration-check`.

## Open decisions, for your review

1. **Ending for a rise keeps its per-batch timing.** The sweep after each batch only looks at that batch's products, as today, so a message is edited minutes after the price rose, not at the end of the round. The round-end sweep covers everything else. The alternative, only the round-end sweep, deletes the per-batch call but delays every edit by up to a round (8 to 16 minutes). I propose keeping both.
2. **A product out of stock counts as gone.** An offer you cannot buy is not an offer. If the store lists it as unavailable for 3 rounds it ends. The cost: a product that is out of stock for 3 rounds (about 3 hours) and comes back is republished through the rule above, since its price will be at or below the old one.
3. **Three misses, as you chose.** With rounds an hour apart that is about 3 hours; a round that does not complete does not count, because nothing is recorded for a chunk the store did not answer.
4. **The sweep needs the `product` row.** An offer whose product row was deleted would never end by price. The project never deletes products (`sync_products` only upserts), so this does not happen today.
