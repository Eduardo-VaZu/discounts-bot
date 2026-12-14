# Story 3: Hourly cap per topic

Covers CAP-3 of `../SPEC.md`. Reads `SentOffer.sent_at`, added by story 2. Replaces the batch cap of 8 (`TOPIC_OFFERS_PER_BATCH`).

## Behavior

- `select_for_topic` counts the offers the topic published in the last hour, subtracts them from `max_per_hour`, and returns at most what is left. With nothing left it returns `None`, like when nothing is new.
- Within one batch the offers still go biggest discount first. Across batches the order is arrival: the cap fills with whatever the round read first.
- An offer the cap held back is not recorded, so a later batch or round selects it again, once the hour that filled the cap has passed.
- The backfill of `/tema crear` and `/tema editar` goes through the same selection, so a new topic also publishes at most its cap.
- A row with no `sent_at` (saved before story 2) never counts.
- The batch cap is removed: the hourly cap is the only one.

## Data

- Migration `0011`: `topic.max_per_hour`, integer, not null, `server_default` 20, plus `CHECK (max_per_hour >= 1)`. Existing topics get 20.
- New repository query `SentOfferRepository.count_since(topic_id, window)`: rows of the topic with `sent_at >= clock_timestamp() - window`. The database clock does both the stamping and the counting, so no Python clock is involved.
- The model gets `Topic.max_per_hour` with default 20. `CreateTopicCommand`, `UpdateTopicCommand` and `TopicContract` do not change.

## Not changing

- `/tema editar` and `/temas`: the cap is not editable or shown in this story.
- The notifier, the pacing and the worker.

## Tests, written first

- Integration (`tests/integration/test_topics.py`): a topic with cap 3 and 5 fresh offers in one batch gets the 3 biggest discounts; the next batch in the same hour gets nothing; with its rows' `sent_at` moved 2 hours back, the next batch gets offers again; with 2 published in the hour only 1 more goes out; a row with no `sent_at` does not count; another topic's offers do not count; a created topic has cap 20. `test_a_topic_gets_a_few_offers_at_a_time_the_biggest_first` is rewritten around a cap instead of the batch of 8.
- Integration, schema: inserting a topic with `max_per_hour` 0 is refused by the database.
- A unit test is not needed: the rule lives in the selection and the query, and both are proved against the real database, as the structure skill asks.
- `make migration-check` agrees with the model after the migration is applied.

## Open decisions, for your review

1. **The cap counts offers, not messages.** An offer published again at a lower price within the hour overwrites its row and counts once. A strict count of messages needs a history table. I propose leaving it: the overshoot is a few messages and only for price drops.
2. **A batch can now publish up to 20 per topic.** At 3 seconds each that is a minute of pacing per topic and batch, so up to two minutes with your two topics in the same group. The batch cap of 8 limited this to 24 seconds. I propose accepting it: the cap per hour is what you asked for, and rounds already take hours.
3. **The cap is not visible.** `/temas` will not show "hasta 20 por hora". Adding it is a few lines in `TopicContract` and `topics_text`, and a test. I propose leaving it out, as the spec's non-goals say.
