# Story 5: Re-read open offers so they end

Covers CAP-5 of `../SPEC.md`. Builds on stories 2-4: Oechsle and Promart read only the top of each department, so a product that left that top is never read again and its published offer would never end. The ending itself already exists (`EndOffersHandler`, `find_open_below`): this story only makes sure the price is re-read.

## Behavior

- At the end of a round, after every store's walk, the worker lists the **open offers** (published, not ended, with a known message, sent in the last 7 days) and re-reads those products that the walk of this round did not read.
- A re-read product goes through the same path as a walked one: `SyncProductsHandler` saves it, price drops go to the subscribers, topics are selected, and a price that went back up ends the offers published at the lower one (`EndOffersCommand`). To do that without copying the loop, the body of the per-batch loop of `scrape_round` moves into one function that both the walk and the re-read call.
- `StoreScraper` gets a second method, `scrape_products(http, skus)`, an async generator of batches like `scrape`. `VtexScraper` implements it: its skus are product ids, so it asks the search API for them 50 per request, repeating `fq=productId:<id>` (checked live: it returns every id), and applies the same seller rule and the same `ScrapedProduct` building as the walk.
- A product the store no longer lists or can no longer sell is simply not returned: its offer stays open, as today for every store. A listing with no category is skipped too, so a saved category is never overwritten by a guess.
- A request that fails costs its 50 products, not the round: it is logged and the next chunk goes on. A store that raises is logged and skipped, like in `scrape_all`, and the other stores are still re-read.
- Plaza Vea is in the same flow, but its full walk already read almost every open offer, so it adds almost no requests.

## Data

- New repository query `SentOfferRepository.find_open_skus(window)`: the distinct `(store, sku)` of the offers with `ended` false, `message_id` not null and `sent_at` within `window` by the database clock, grouped by store. A row with no `sent_at` is left out.
- New query use case `use_cases/topics/list_open_offers/` (query, contract, handler, a read with no transaction) returning the skus by store, wired in `dependencies.py` and in `worker.py`. The window is the query's default, 7 days.
- New abstract method `StoreScraper.scrape_products`; the test fakes of `test_scrape_all.py` implement it. A sibling of `scrape_all`, `scrape_products_all`, applies the failure isolation per store.
- No schema change and no migration.

## Not changing

- `EndOffersHandler`, `find_open_below`, the bot messages and the topics' selection.
- Ending an offer whose product became unavailable.
- The window is not a setting.

## Tests, written first

- Unit, `test_vtex.py`: 120 skus take 3 requests of 50, 50 and 20, each with one `fq=productId:` per sku; the products come back as `ScrapedProduct`s with the seller rule of the walk; a failing request does not lose the other chunks; a sku the store does not list gives nothing, and no empty batch; a listing with no category is skipped.
- Unit, `test_scrape_all.py`: a store that fails while re-reading does not stop the others; a store with no skus is not asked.
- Integration, `tests/integration/`: `find_open_skus` returns an open offer with a message in the window; leaves out an ended offer, one with no message, one older than the window, one with no `sent_at`; gives each `(store, sku)` once when two topics published it; groups by store.
- Unit, `src/tests/test_worker.py`: with an open offer of a product the walk did not read and a store that now shows it at a higher price, a round ends that offer and edits its message; a product the walk did read is not asked for again.
- `make test-int` runs, since a repository changed.

## Open decisions, for your review

1. **7 days is the window.** About 69 offers an hour is about 11,600 offers a week, so at most about 230 requests per store to re-read them all. Older offers are never ended. A longer window costs more requests for messages nobody reads anymore. I propose 7 days, fixed.
2. **An offer whose product disappears or sells out stays open.** Ending it needs a new rule: what is "ended" when a store no longer lists the product, and a product out of stock for an hour would end its offer. I propose leaving it out, as today.
3. **The re-read runs once, at the end of the round**, not after each store. A round is one walk per store, so an offer is re-read once per round either way; at the end is the simplest. I propose that.
4. **A product the walk already read in this round is not re-read.** It saves requests and changes nothing, since the walk gave its current price. I propose that.
