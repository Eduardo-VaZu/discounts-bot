# Publishing today

How topic offers are sent now and which part each capability changes. Facts checked on 2026-12-14.

| Piece | Today | Changes for |
|---|---|---|
| `worker.publish_topic_offers` | Photos first (`PHOTOS_PER_BATCH` = 3, `PHOTO_MIN_PERCENT` = 60), the rest as one text, records only delivered offers | CAP-1, CAP-2; `PHOTO_MIN_PERCENT` and `PHOTOS_PER_BATCH` go away, every offer with an image is a photo |
| `select_for_topic` | Sorts by discount, caps at `TOPIC_OFFERS_PER_BATCH` = 8 per batch, skips offers not below the last published price | CAP-3 (cap by hour, not by batch) |
| `TelegramNotifierAdapter` | Sends directly; no pacing, no `retry_after` handling | CAP-2 |
| `SentOffer` | `message_id`, `position`, `block`, `ended`; no timestamp | CAP-3, CAP-4 need `sent_at` |
| `Topic` | `min_percent`, `max_percent`, `categories`, `enabled` | CAP-3 needs `max_per_hour` |
| `worker.scrape_forever` | One loop, a round then a sleep of `SCRAPE_INTERVAL_MINUTES` | CAP-4 needs an hourly task beside it |
| `end_offers` / `edit_topic_message` | Edits one message holding several blocks, by `position` | Keeps working; `position` is always 0 |

Live data: 2 topics (10 a 39% Bebidas, 80 a 99% Tecno) and 90 rows in `SentOffer`, 29 with a `message_id`.
