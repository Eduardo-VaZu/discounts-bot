---
id: SPEC-per-offer-messages-and-hourly-report
companions: [publishing-today.md]
sources: []
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents listed in frontmatter are for traceability — consult them only if you need narrative rationale or prose color this contract intentionally omits.

# Per-offer messages and an hourly discount report

> **Superseded in part (2026-12-29).** The topics now publish one digest per hour grouped by store, chosen among all the stores; only exceptional offers keep CAP-1's own message, and the hourly report is gone. The README says how it works today.

## Why

An opportunity to capture, plus a pain. Today a topic gets up to 8 offers glued into one text, so a reader scans a wall of blocks and the ended-offer edit rewrites the whole message. The operator's other bot sends one message per result and reads better. Sending one message per offer is only safe if sends are paced: Telegram allows about 20 messages per minute per group and about 1 per second per chat, and the notifier has no pacing or `retry_after` handling today. An hourly report gives group members one place to see what the hour brought.

## Capabilities

- **CAP-1**
  - **intent:** A topic receives every offer it publishes as its own text message, instead of a grouped text.
  - **success:** A batch of N selected offers produces N notifier sends, each recorded in `SentOffer` with its own `message_id`; no message holds more than one offer block.

- **CAP-2**
  - **intent:** Publishing paces its sends per chat and honors Telegram's `retry_after`, so a burst never gets the bot throttled or silently drops offers.
  - **success:** With 100 offers selected for one chat, a test under a fake clock shows sends spread at no more than 20 per minute. A 429 with `retry_after` delays and retries the send. An offer whose send finally fails stays unrecorded and is selected again next round.

- **CAP-3**
  - **intent:** Each topic publishes its offers as they are read during the hour, in arrival order, up to `max_per_hour` in a rolling hour.
  - **success:** A topic with `max_per_hour` 10 and 25 qualifying offers read across the hour publishes the first 10 as they arrive and the other 15 stay unrecorded; offers older than an hour stop counting against the cap, so held-back offers publish in a later hour if still selected.

- **CAP-4**
  - **intent:** Once an hour, each active topic gets, inside the topic itself, one report of what it published in the last hour. Its content follows the topic's own discount range and categories.
  - **success:** After an hour in which a topic published 12 offers, it receives exactly one report message with the count 12, the top 5 by discount and the number ended. An hour with nothing published sends no report.

- **CAP-5**
  - **intent:** Every offer the bot shows, in the commands and in the price drops to subscribers, looks like a topic offer.
  - **success:** `/ofertas`, `/categorias` and `/buscar` answer with one text message per product, and a price drop reaches each subscriber the same way with the previous price struck. No command answers with several offers in one message.

- **CAP-6**
  - **intent:** No offer is sent as a photo message: every offer is one compact text block like the reference group's, with the product image as its preview.
  - **success:** For any product, the message `send_offer` sends is a text with no photo and no inline buttons: a first line `🛍` and the store in capitals, then a line with the price, the struck previous price and `▼N%` when the discount is 1% or more, the product name linked to the product and, when the product has a cart link, `🛒` linked to the cart. When the product has an image, the message asks Telegram to preview that image, small, with the text; when Telegram cannot fetch it, or the product has none, the text still goes out alone. Ended-offer edits drop the preview.

## Constraints

- Pacing is per chat, not per topic: every topic of a group shares the group's limit.
- An offer is recorded only after Telegram delivered its message, and an unrecorded offer is selected again next round.
- Marking an ended offer (`❌`) keeps editing the published message, now one offer block per message. Messages already published as photos still exist, so the notifier keeps editing their caption.
- Schema changes go through migrations. New columns are nullable or have a default, and a row without `sent_at` counts as older than any hour window.
- Pacing waits must not stop bot polling.
- `max_per_hour` is 20 per topic. Once a topic reaches it, better offers read later that hour wait for the next hour.

## Non-goals

- `/alerta`, `/top` and the pinned legend (ideas 9, 10, 11) and the overlap of topic ranges: each gets its own spec.
- Editing `max_per_hour` from `/tema editar`.
- A photo message, its caption or its buttons: the image is only a preview.
- A "siguiente" pagination button in `/ofertas`: one message per offer in topics removes the need there.
- A report across groups or across the whole catalog.

## Success signal

Over a full scraping round, each topic of the group shows one message per offer with no flood-control errors in the worker logs, and once an hour a report appears in each topic that published something. Checked against the worker logs and the group itself.

## Assumptions

- "One discount per message" means one offer that qualifies for a topic.
- Pacing lives in the Telegram notifier adapter, one clock per chat; the `Notifier` port keeps its signatures.

## Open Questions

- Topic ranges can overlap (an offer of exactly 80% fits both 60-80 and 80-99): should `/tema crear` reject overlaps in the same categories? Outside this spec, raised because per-offer messages make a duplicate more visible.
