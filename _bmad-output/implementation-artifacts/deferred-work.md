- source_spec: `_bmad-output/implementation-artifacts/spec-plazavea-discounted-products-by-category.md`
  summary: Make the products sync batch its reads and writes instead of one query per product.
  evidence: PlazaVea alone can return ~15k products per round; `SyncProductsHandler` does a `find_by_store_and_sku` plus a `save` for each one inside one transaction, hourly.

- source_spec: `_bmad-output/implementation-artifacts/spec-record-topic-offers-after-delivery.md`
  summary: Decide what happens to a topic that never delivers (deleted by hand, bot kicked): today its top 8 offers stay unrecorded and are reselected, resent and logged every round.
  evidence: `notify_topic` now returns False for every `TelegramAPIError`, so a permanent failure is retried each batch of each round and the same 8 offers block newer ones; the build spec forbids a retry limit, backoff or counter, so it needs an intent decision (pause the topic after N failures, record on a permanent error, or tell the admin).
