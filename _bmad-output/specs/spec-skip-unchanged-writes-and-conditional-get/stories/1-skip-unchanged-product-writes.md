# Story 1: Skip writes of unchanged products

Covers CAP-1 of `../SPEC.md`. Touches `SyncProductsHandler` only.

## Behavior

- For each scraped product that already exists, compare `name`, `url`, `price`, `category`, `list_price`, `image_url` and `cart_url` with the saved row, and `lowest_price` with `min(saved lowest or old price, new price)`.
- If nothing differs and `now - updated_at < TOUCH_AFTER`, the product is not added to `to_save` and `updated_at` is not touched.
- If something differs, or the row is `TOUCH_AFTER` old or older, assign the fields, set `updated_at = now` and add it to `to_save`, as today.
- `TOUCH_AFTER = timedelta(days=1)`, a module constant in the handler with a one-line comment: `updated_at` is also the "last read" mark that `fresh()` checks against `FRESH_FOR` (7 days), so an unchanged product is still touched daily.
- A new product is inserted as today. The `PriceChange` logic (`old_price != scraped.price`, `record_low`) does not move.
- Compare `Decimal` values by value (`Decimal("100.00") == Decimal("100")`), as the existing "same price is no change" test needs.

## Not changing

- `ProductRepository`, `fresh()`, `FRESH_FOR`, the model, any migration.
- Handlers that read `updated_at` (search, offers, categories, backfill).

## Tests, written first (`tests/integration/test_products.py`)

Reuse `scraped`, `sync_one`, `age`, `statements_of_a_sync` and the `before_cursor_execute` listener already in the file. Add a helper that collects statement text, not only a count.

1. **Second identical sync writes nothing.** Sync 60 products, sync the same 60 again: the second sync issues no statement starting with `INSERT` or `UPDATE`. Red today (one UPDATE batch).
2. **`updated_at` stays put.** After the second identical sync, each row's `updated_at` equals its value after the first.
3. **Mixed batch.** Sync 60; sync again with 1 changed price and 59 same: the 59 keep their `updated_at`, the changed one advances, and the returned changes list has exactly that one.
4. **Old unchanged product is touched.** `age(session, name, 2)` (older than `TOUCH_AFTER`), sync the same data: `updated_at` advances.
5. **Each field counts.** Parametrized over name, url, category, list_price, image_url, cart_url: changing only that field saves the row and moves `updated_at`.
6. **Legacy row with `lowest_price` null** is backfilled by the next sync (it is a change).
7. **Regression, must stay green:** `test_the_sync_still_finds_a_product_not_read_for_a_week_and_it_comes_back`, `test_a_price_below_every_price_seen_is_a_record_low`, `test_the_same_price_is_no_change`, and the two statement-count tests.
8. **Boundary:** a row aged just under `TOUCH_AFTER` is not touched; a row aged exactly or over is.

`make test-int`, `make lint` and `make typecheck` pass.

## Verify in the real database (not a CI test)

Run two rounds of one store against the dev database and compare `n_tup_upd` and `n_tup_hot_upd` of `product` in `pg_stat_all_tables` before and after the second round: the second round should add close to zero updates for unchanged rows. Record the numbers in the story's report. Stats reach `pg_stat` with a short delay.

## Open decisions, for your review

1. **`TOUCH_AFTER` of 1 day.** It leaves 6 days of margin before `fresh()` hides a product. A shorter value writes more; a longer one narrows the margin if rounds fail for days. I propose 1 day.
2. **Dead tuples still appear once a day per row.** That is 1 write per product per day instead of per round (hourly): about 24x fewer for hourly rounds, assuming nothing else changes (arithmetic, not measured).
3. **A cheaper "last read" mark** (a separate narrow column or table) would stop even the daily write, at the cost of a migration. Not proposed here.
