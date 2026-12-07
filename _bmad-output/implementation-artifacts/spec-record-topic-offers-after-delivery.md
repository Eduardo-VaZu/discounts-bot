---
title: 'Record topic offers as published only after Telegram delivered them'
type: 'bugfix'
created: '2026-12-07'
status: 'done'
baseline_commit: '8f3e31009241c3480b42e1d2ace2a03736f74c3f'
route: 'dispatch'
review_loop_iteration: 0
context: []
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Problem:** `select_for_topic` saves the offers in `sentoffer` before the worker sends them, and `TelegramNotifierAdapter.notify_topic` swallows every `TelegramAPIError`. A 429, a topic deleted by hand or a missing right leaves offers marked as published that no one received, and they are never retried unless their price drops again. Found in the code review of d19429f, d587f95 and fc84209.

**Approach:** Selecting only reads. `Notifier.notify_topic` returns whether the text was delivered, and the worker records the offers (a new use case) only when it was, in both the scraping round and `fill_topic`.

## Boundaries & Constraints

**Always:** Follow `backend-structure` (new use case folder, command, handler, `dependencies.py`) and `ub-mode` (failing test first). A failed send leaves `sentoffer` untouched, so the next round or backfill selects the same offers again. The `allowed` list is checked before sending, so a chat off the list never gets its offers recorded. Recording after a successful send may repeat a message if recording itself fails; that is accepted (at least once beats lost).

**Never:** No migration and no change to the `sentoffer` table. No retry loop, backoff or counter inside the notifier or the worker: the next round is the retry. No change to `notify` (the price-drop broadcast). No `# type: ignore`, `# noqa` or `# pyright: ignore`.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Delivered | `notify_topic` returns True | Offers recorded; the same product at the same price is not selected again | N/A |
| Refused | `notify_topic` returns False (`TelegramAPIError`) | Nothing recorded; the next round selects the same offers | Logged by the adapter, as before |
| Chat off the allow list | topic of a chat not in `allowed` | Nothing sent, nothing recorded | N/A |
| Backfill refused | `fill_topic` send fails | Nothing recorded; a later backfill or round retries | N/A |
| Topic deleted before recording | send succeeded, topic row gone | Recording does nothing | No error raised |
| No bot token | `LogNotifierAdapter` | Counts as delivered | N/A |

</frozen-after-approval>

## Code Map

- `backend/src/notifications/notifier.py` -- abstract `notify_topic` returns `None`; make it return `bool`.
- `backend/src/notifications/telegram_notifier_adapter.py:37-42` -- True after `_send`, False in the `except TelegramAPIError`. `notify` stays as is.
- `backend/src/notifications/log_notifier_adapter.py` -- return True.
- `backend/src/use_cases/topics/select_topic_offers/select_for_topic.py:31-33` -- the `upsert_prices` call to remove; its docstring says "it writes".
- `backend/src/use_cases/topics/select_topic_offers/select_topic_offers_contract.py` -- `TopicOffers` lacks the topic id and the (store, sku, price) of each offer; `ProductContract` has no sku, so do not reuse it for recording.
- `backend/src/use_cases/topics/select_topic_offers/select_topic_offers_handler.py` -- docstring says it remembers; callers: `worker.py` and `BackfillTopicHandler`.
- `backend/src/persistency/repositories/sent_offer/sent_offer_repository.py` -- `upsert_prices(topic_id, {(store, sku): price})`, reuse as is. `topics.find_by_id` tells if the topic still exists.
- `backend/src/use_cases/topics/dependencies.py` -- add `mark_offers_published_handler`.
- `backend/src/worker.py:80-97, 191-197` -- `scrape_round` and `fill_topic` both send then must record; one shared helper, `allowed` check first.
- Tests to adapt: `tests/integration/test_topics.py` and `test_topic_backfill.py` (they assume selecting records), `src/tests/test_worker.py`, `src/notifications/tests/test_telegram_notifier_adapter.py`.

## Tasks & Acceptance

**Execution:**
- [x] `backend/src/notifications/notifier.py`, `telegram_notifier_adapter.py`, `log_notifier_adapter.py` -- `notify_topic` returns whether it delivered -- the worker needs the outcome
- [x] `backend/src/use_cases/topics/select_topic_offers/select_topic_offers_contract.py`, `select_for_topic.py`, `select_topic_offers_handler.py` -- `TopicOffers` carries `topic_id` and the `(store, sku, price)` list; selecting stops writing -- selection must not decide what was published
- [x] `backend/src/use_cases/topics/mark_offers_published/` -- command, handler and barrel; skips a topic that no longer exists -- records only what was delivered
- [x] `backend/src/use_cases/topics/dependencies.py`, `backend/src/worker.py` -- one helper sends to the topic and records on True, used by `scrape_round` and `fill_topic`; `allowed` is checked before it -- one place for the rule
- [x] Tests: failing first for every I/O row (unit for the notifier and the worker helper with fakes, integration for select, mark and backfill)

**Acceptance Criteria:**
- Given a send that returns False, when the next round selects the same products, then the topic gets them again.
- Given a send that returns True, when the next round selects the same products at the same price, then they are not sent again.
- Given the existing suites, when `make lint typecheck test-unit test-int migration-check` run, then all pass.

## Implementation Notes

## Spec Change Log

## Review Triage Log

| # | Finding (layers) | Verdict | Route / evidence |
|---|------------------|---------|------------------|
| 1 | `fill_topic` closure in `main()` has no test; removing the record or the `allowed` check passes every test (verification-gap) | medium | patch. Pre-verified: no test runs the closure or `backfill_topic`; it is now the only place that records backfilled offers. |
| 2 | A dead or refused topic keeps its top 8 offers unrecorded, so each round reselects and resends them and logs every time (blind-hunter, edge-case-hunter) | medium | defer. Real and caused by this change, but the frozen `Never` rules out retry limits, backoff and counters; the fix needs an intent decision (what to do with a topic that never delivers). |
| 3 | Mark failure after a delivered send is not caught: aborts the rest of the round and resends delivered offers (blind-hunter, edge-case-hunter, verification-gap other) | low | rejected. The spec accepts a repeated message; a database that fails at that moment fails the next sync too, and the next round recovers. Fix adds a broad `except`. |
| 4 | Backfill racing a round can send the same offers twice; select, send and mark are three steps (blind-hunter, edge-case-hunter, claim) | low | rejected. Needs `/tema` at the instant a round selects the same topic; the spec accepts at-least-once; the fix is a lock. |
| 5 | Non-Telegram errors out of `notify_topic` abort the round (blind-hunter, edge-case-hunter) | false | aiogram's `AiohttpSession` turns `TimeoutError` and `ClientError` into `TelegramNetworkError`, a `TelegramAPIError`, which the adapter catches. |
| 6 | A response lost after Telegram accepted the message returns False and the offers repeat (edge-case-hunter) | low | rejected. Same accepted at-least-once trade-off as 4. |
| 7 | `TopicOffers.prices` duplicates `products` as a parallel list (blind-hunter) | low | rejected. Both lists are built from the same `shown` in one function; a restructure is more than a direct fix. |
| 8 | `MarkOffersPublishedHandler` check-then-write race with a topic delete (blind-hunter) | low | rejected. The window is a few milliseconds inside one transaction; the failure is loud and recovers next round. |
| 9 | A delayed mark can overwrite a lower recorded price (edge-case-hunter) | low | rejected. Needs two marks of one sku racing; `upsert_prices` replacing the price is pre-existing. |
| 10 | Off-list chats are reselected every round; a session per delivered batch (blind-hunter, edge-case-hunter) | low | rejected. Topics only exist in allowed chats unless the list changes later; the cost is negligible. |
| 11 | Tests miss refused topic not blocking the next, partial batch, failing mark (blind-hunter) | low | rejected. The loop continues after `publish_topic_offers` returns; the failing-mark case is rejected in 3. The backfill allow-list case goes with 1. |

## Verification

**Commands:**
- `make lint && make typecheck` -- expected: no errors
- `make test-unit && make test-int` -- expected: all pass
- `make migration-check` -- expected: no new operations
