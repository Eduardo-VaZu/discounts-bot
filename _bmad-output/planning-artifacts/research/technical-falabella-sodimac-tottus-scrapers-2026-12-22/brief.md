# Deep-research prompt: reading Falabella, Sodimac and Tottus (Peru)

Paste everything below the line into your deep-research tool.

---

## Role and decision

You are doing technical research to support one engineering decision: **how to add the Peruvian online stores Falabella, Sodimac and Tottus to a price-discount tracker**, and whether all three are worth adding.

The tracker is a Python worker. It reads each store periodically, stores every product's current price, and alerts on discounts of 10% or more and on price drops. It prefers plain HTTP with `httpx`; a headless browser (Playwright) is acceptable only when plain HTTP cannot read the store. It sends one request at a time to each store, with a pause between requests.

For every product it needs: a stable SKU, name, product URL, category, current price, price before discount, image URL, and optionally an add-to-cart link. It must also be able to re-read specific products by the SKU it saved earlier, and tell "no longer for sale" apart from "the request failed".

## Questions

Answer each question for each of the three stores, on their Peruvian sites only.

### 0. Shared platform
- What are the current public domains of the three stores in Peru?
- Do they share one e-commerce platform, API and SKU space? Could one parametrised client read all three, and where do they differ?
- Does the same product appear under more than one of the three sites?

### 1. Access
- How can the catalog and prices be read today: JSON endpoints, data embedded in the HTML (for example `__NEXT_DATA__`), server-rendered HTML, or sitemaps? Give exact URL patterns, parameters, required headers and a short sample of the response structure.
- Does plain HTTP from a server work, or is JavaScript execution needed?
- Which bot protection is in front of each site, and what triggers it (rate, headers, IP type, geography)?
- Do prices or availability depend on a selected district, zone or store? How is that selected in a request?

### 2. Data
- Which identifier is stable over time: product ID, SKU or variant ID? How are variants (size, colour) represented?
- Which price fields exist (regular, internet, CMR card or other loyalty price, unit price)? Which one does a buyer without the store card pay, and how is the card price marked?
- How are third-party marketplace sellers distinguished from the store's own offers? How is out-of-stock shown?
- How can products be re-read by SKU, one at a time or in batches? What does the site answer for a removed product?
- Is there a URL that adds a product to the cart?

### 3. Volume and pacing
- How large is each catalog, and how is the category tree exposed?
- Can a listing be sorted or filtered by discount? Is that order accurate?
- What are the page size and the maximum reachable page or offset per query?
- Which rate limits have been observed? Are `ETag` or other conditional requests supported?

### 4. Rules and risk
- What do `robots.txt` and the terms of use say about automated access? Quote the relevant lines.
- What have public scrapers of these sites (repositories, articles, issue threads) found, and what broke for them? Check whether each problem still applies.
- Is there an official product feed, affiliate feed or public API that would avoid scraping?

## Evidence rules

- Every claim carries a **source URL and its publication date**. If there is no date, say so and give the date you accessed it.
- Do not answer from memory or training data. A claim you cannot source is listed as unverified.
- Mark each technical claim as **observed live** (you fetched it yourself), **official** (the company's own documentation or pages) or **third party**.
- Endpoints, page structure and bot protection: use sources from the last 6 months. Flag anything older as possibly stale.
- Require **two independent sources** for: endpoint behaviour, presence of bot protection, pagination limits, catalog size and rate limits. Flag claims that have only one.
- Report evidence that contradicts your recommendation. When sources conflict, show both.
- Say what you looked for and could not find. Do not fill gaps with guesses.
- Do not suggest ways to bypass CAPTCHAs or bot-protection challenges.

## Output

In English, in this order:

1. **Summary**: the recommended approach and the order in which to add the stores, in under 200 words.
2. **Findings**, one section per question group (0 to 4), with a comparison table across the three stores and inline citations `[n]`.
3. **Recommendation** per store: add now, add later or do not add, with the reason and the main risk.
4. **Open questions** that need a live test, each with the exact request to try.
5. **Sources**: numbered list with title, publisher, URL, publication date and access date.
