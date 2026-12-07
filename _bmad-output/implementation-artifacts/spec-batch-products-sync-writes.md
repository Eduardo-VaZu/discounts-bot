---
title: 'Batch the writes of the products sync'
type: 'refactor'
created: '2026-12-07'
status: 'done'
baseline_commit: 'fa001085566455be18c915424b011ec9d2daaadc'
route: 'oneshot'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `SyncProductsHandler` reads in chunks but still calls `ProductRepository.save` once per product, and `save` flushes each time: one round trip per product, ~15k per PlazaVea round, hourly (first entry of `deferred-work.md`).

**Approach:** Add `save_all` to the repository port and its adapter (`add_all` plus one flush), and make the handler collect every new or changed product and save them in one call. Same behavior: every product saved, same `PriceChange` list, same unit of work. A test counts the SQL statements of a sync and requires the count not to grow with the number of products.
</frozen-after-approval>

## Implementation Notes

- `BaseRepository.save_all` (port) and `BaseRepositoryAdapter.save_all` (`add_all` plus one flush) are new; every repository inherits them.
- `SyncProductsHandler` collects each new or changed product in `to_save` and calls `products.save_all` once, after the loop. A sku repeated in one batch still updates the product created a moment before, as it did.
- Tests (`tests/integration/test_products.py`): count the SQL statements of a sync through the engine's `before_cursor_execute` event; 3 and 60 products must cost the same, for new and for changed products. Red before the change (61 against 4), green after.
- `save` stays: other handlers use it for one model.

## Review Triage Log

Blind Hunter was the only review layer defined for this run.

| # | Finding | Verdict | Evidence |
|---|---------|---------|----------|
| 1 | The two new tests pass if `save_all` saves nothing | low | rejected. `test_a_new_product_is_saved_with_no_change` and `test_a_new_price_is_a_change` fail if nothing is saved; the new tests only pin the statement count. |
| 2 | "Does not grow" holds only up to SQLAlchemy's 1000-row insert page | low | rejected. ~15 statements instead of ~15k is the goal met; a multi-page test costs a large fixture for no new behavior. |
| 3 | Every known product is still updated each round (`updated_at`) | low | rejected. Pre-existing and decided in the PlazaVea spec ("every product is saved"); now one batched statement; an `ON CONFLICT` rewrite is more than a direct fix. |
| 4 | A sku repeated in one batch is untested and lands twice in `to_save` | low | rejected. Each scraper dedupes by product id, so a repeat is not reachable; `add_all` of the same instance twice is harmless. |
| 5 | `save_all([])` still flushes; no direct adapter test; docstring describes the implementation | low | rejected. An empty flush is a no-op; the adapter is exercised by every sync test. |
| 6 | The first entry of `deferred-work.md` is still open; "61 against 4" not recorded | false | The workflow forbids editing old entries; the red run (61 against 4) was run and seen before the change. |
| 7 | The `descuentos` to `discounts-bot` rename is incomplete in `CLAUDE.md` and `README.md` | false | Those files are the user's own uncommitted work, not part of this change and not committed by it. |
| 8 | The README rewrite is unrelated to the batching | false | Same: not part of this diff. |
| 9 | Two README claims are not backed by the changed files | false | Same: not part of this diff. |
