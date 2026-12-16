# Story 6: Plaza Vea with the capped walk

Covers CAP-6 of `../SPEC.md`. Builds on stories 2 and 5: the capped walk and the re-read of open offers already exist and run for Oechsle and Promart.

## Behavior

- `STORES` builds Plaza Vea with `pages_per_department=5`, like the other two. The internal departments filter stays.
- A round then reads, per department, the 250 biggest discounts: at most about 175 requests (35 departments, 5 pages) and about 3 minutes at Plaza Vea's 0.2-0.3 s per page, instead of ~11,400 requests and ~5 hours.
- **What stops being refreshed.** Of the ~364k Plaza Vea rows, only each department's top and the open offers (re-read by story 5) are read again. The rest keep the price they had on the last round of the full walk. Nothing deletes them: the sync never deletes a product.
- **What would go wrong with a frozen row**, and the fix this story includes: `/buscar`, `/ofertas`, `/categorias` and the backfill of `/tema crear` read the saved rows without looking at their age, so a frozen row would be offered at a price that is no longer true. Those four queries get a freshness rule: a product whose `updated_at` is older than 7 days is not returned. The same rule protects Oechsle and Promart, whose products also leave the top.
- Price-drop alerts to subscribers follow what a round reads, so they cover the top of each department, the open offers and any product that moves into the top, not the whole catalog.

## Data

- No schema change, no migration: `Product.updated_at` already exists and `SyncProductsHandler` already sets it on every save.
- One constant in the product repository adapter, `FRESH_FOR = timedelta(days=7)`, applied to `search`, `search_discounted`, `find_discounted_between` and `count_offers_by_department` as `updated_at >= now - FRESH_FOR`. The database clock helper `since` of the sent-offer adapter moves to a shared module of `persistency/repositories/` so both adapters use it, never copied.
- `find_by_store_and_skus`, the one the sync uses, is not filtered: a stale row must still be found so the sync updates it instead of creating a second one.

## Not changing

- The capped walk, the re-read, the topics' selection, the bot texts.
- Rows are not deleted and the window is not a setting.
- Oechsle and Promart in `STORES`.

## Tests, written first

- Unit, `stores/tests/test_plazavea.py`: the Plaza Vea entry of `STORES` is built with `pages_per_department=5` and keeps its internal departments (`O`, `M`, the checkout one are not read), over a saved Plaza Vea page like the Oechsle and Promart ones.
- Integration, `tests/integration/test_products.py`: for each of the four queries, a product saved 8 days ago is left out and one saved now is returned; `find_by_store_and_skus` still finds the old one; after a sync that saves the old product again it is returned again.
- A live run of the Plaza Vea entry, recorded in the story (requests, minutes, products saved), at most 15 minutes. Not a test.
- `make test-int` runs, since a repository changed.

## Open decisions, for your review

1. **Hide, don't delete.** Old rows stay in the table and only the four queries skip them. Deleting would need a job and would break "the sync never deletes a product". I propose hiding.
2. **`/buscar` also hides them.** After a week `/buscar laptop` finds only what rounds still read, about 9k Plaza Vea products plus the other two stores, not the 364k of today. The alternative is to leave `/buscar` unfiltered and show possibly wrong prices. I propose hiding: a wrong price is worse than no result.
3. **7 days.** It matches the window of story 5, so every published offer is both re-read and visible for the same time. A product that stays out of the top for a week disappears from the bot until a round reads it again. I propose 7 days, fixed.
4. **The freshness rule goes in this story, not apart.** Without it this story makes the bot show frozen prices, so it cannot ship alone. I propose keeping it here.
