# Story 2: One message per offer, with its photo

Covers CAP-1 of `../SPEC.md`. Adds `SentOffer.sent_at`, which stories 3 and 4 read. Story 1 (pacing) is done, so the notifier already spaces its sends per chat.

## Behavior

- `publish_topic_offers` sends each selected offer as its own message, in the order the selection gives (biggest discount first).
- An offer with an `image_url` goes through `notify_topic_photo`: caption from `photo_caption`, buttons from `photo_buttons`.
- An offer with no image, or whose photo the notifier reports as not delivered (`None`), goes through `notify_topic` as `offer_block`, with its links in the text.
- Each delivered offer is recorded with its own `message_id`, `block` (the caption or the text it was sent with), price and `sent_at`. `position` stays 0.
- An offer is recorded only when one of its two tries was delivered. If both fail it stays unrecorded and the next round selects it again.
- `PHOTO_MIN_PERCENT`, `PHOTOS_PER_BATCH` and the grouped text of `offers_text` for topics go away. `/ofertas` keeps `offers_text`.

## Data

- Migration `0010`: `sentoffer.sent_at`, timestamptz, nullable. A row saved before has `NULL`.
- The repository sets `sent_at` to the database's `clock_timestamp()` (not `now()`, which is the start of the transaction) when it upserts a published offer, and resets it when the same offer is published again at a lower price.
- `OfferPrice` and `SentRecord` do not carry `sent_at`: the database sets it, so no handler passes a time.
- `position` is kept, always 0 on new rows: the migration stays backward compatible while the old version still serves. Dropping it is a later cleanup.

## Not changing

- The `Notifier` port and `TelegramNotifierAdapter`.
- `EndOffersHandler` and `edit_topic_message`: a message now holds one block, so ended-offer editing works as is.
- The batch cap: see Open decisions.

## Tests, written first

- Unit (`tests/test_worker.py`): N selected offers produce N sends, none with more than one block; an offer with an image uses the photo path with caption and buttons; an offer with no image uses the text path; a photo that comes back `None` falls back to text and is recorded with the text block; both failing leaves it unrecorded; the recorded `message_id` is the one each send returned.
- Integration: `upsert_prices` sets `sent_at`, a later upsert moves it forward, and a row saved without it reads `NULL`; `test_end_offers.py` still passes with one block per message.
- `make migration-check` agrees with the model after the migration is applied.

## Open decisions, for your review

1. **Keep `TOPIC_OFFERS_PER_BATCH` (8) until story 3.** Without any cap a topic would publish every fresh offer it finds, and at 3 seconds each a large batch holds up scraping for minutes and floods the group. I propose keeping 8 per batch here and letting story 3 replace it with the hourly cap. The alternative is to ship stories 2 and 3 together.
2. **Text offers keep inline links.** Photos use buttons; adding buttons to text messages needs a new `notify_topic` parameter, a port change. Text offers are rare (33 of 352 503 products have no image), so I propose leaving it.
3. **Pacing holds up scraping.** A topic that matches many offers in a batch now takes up to 3 seconds per message, and the round waits. Rounds already take hours; with the cap of 8 and 2 topics this adds under a minute per batch. I did not measure it.
4. **Filling a new topic.** `/tema crear` and `/tema editar` publish the offers the database holds, now up to 8 separate messages, about 24 seconds. Telegram's polling handles the command as its own task, so the bot keeps answering.
