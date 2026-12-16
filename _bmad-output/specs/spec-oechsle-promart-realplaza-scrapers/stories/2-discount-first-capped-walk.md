# Story 2: Discount-first capped walk per department

Covers CAP-4 of `../SPEC.md`. Builds on `VtexScraper` from story 1 (`backend/src/scraping/stores/vtex.py`). No store uses it yet: Plaza Vea keeps its full walk and Oechsle and Promart come in stories 3 and 4.

## Behavior

- `VtexScraper` gets a constructor parameter `pages_per_department: int | None = None`. `None` is today's full walk, untouched. A number switches the scraper to the capped walk below.
- Capped walk, per department of the tree (internal departments still skipped): one query `fq=C:/<department id>/` with `O=OrderByBestDiscountDESC`, pages of 50 from `_from=0`. The department is never split into its children: the cap (250 items by default) is far under the 2500 query limit.
- It stops at the first of: the page cap; the end of the department (`total`); a page that holds no product with a discount of 10% or more.
- "Discount" is the one of the offer the scraper saves for that product (the first available one with a price above 0), as a percent of its list price. A product with no buyable offer counts as no discount.
- The stop is by whole page, never by one product: Promart's order is noisy, so a page with one 0% item among 20% items goes on.
- Every product of every page read is saved and batched as today, including the ones on the last page that are under 10%. One batch per department, deduped by product id, never empty.
- A failing department is logged and skipped like today (`_read_or_log`); the others go on.

## Data

- No schema change, no new model: `ScrapedProduct` is the same.
- One module constant `MIN_DISCOUNT_PERCENT = 10`, with a comment that it is the lowest topic minimum.

## Not changing

- Plaza Vea's walk and its tests: `pages_per_department` stays `None` there.
- `STORES`, the sync, the topics, the worker.
- Intelligent Search: this story uses the legacy `O=OrderByBestDiscountDESC` only. Story 4 checks it live for Promart.

## Tests, written first

Unit, in `stores/tests/test_vtex.py`, over `MockTransport` pages:

- A capped scraper sends `O=OrderByBestDiscountDESC` and `fq=C:/<department id>/`, and a full-walk scraper does not send `O`.
- With 150 discounted products and `pages_per_department=2`, it asks for `_from` 0 and 50 only and saves 100.
- With a first page of discounted products and a second page whose products are all under 10%, it saves both pages and does not ask for the third.
- A page with no product at 10% or more on the very first page still saves that page, then stops.
- A page with one product at 0% among products at 30% does not stop the walk.
- A department with 5000 products and children is read through its own id, never through its children, up to the cap.
- A department that ends before the cap (total 70) asks for 2 pages.
- A failing department does not lose the others in capped mode.

No integration test: the scraper never touches the database.

## Open decisions, for your review

1. **The stopping page is saved whole**, even its products under 10%. This keeps the rule "every product is saved, so price changes keep being tracked". The alternative drops them and saves a few dozen fewer rows per department. I propose saving them.
2. **The 10% floor is a constant**, the lowest topic minimum today. If you later create a topic under 10%, the floor must go down by hand: the scraper never reads topics. Reading it from the database would break "a scraper never touches the database". I propose the constant.
3. **Legacy sort only for now.** It is strictly ordered on Oechsle and noisy on Promart; story 4 decides whether Promart switches to Intelligent Search, which would add a second way to read a page. I propose leaving that out of this story.
4. **Parameter name and meaning**: `pages_per_department`, pages of 50, `None` for the full walk. A cap given in products would force a page size that is not 50 near the end. I propose pages.
