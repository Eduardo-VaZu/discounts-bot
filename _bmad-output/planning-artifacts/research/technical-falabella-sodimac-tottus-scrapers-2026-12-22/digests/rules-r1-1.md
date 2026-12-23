# Rules and risk: Falabella, Sodimac, Tottus (Peru). Round 1

Accessed 2026-12-22 for every source. Only one short line is quoted verbatim (copyright limit on fetched documents); other clauses are paraphrased, with section numbers so they can be checked. This is research, not legal advice.

Class: P = primary page or document read; S = seen only as a web-search summary; T = third-party commentary.

## Findings

### Terms

1. **claim:** The only Falabella.com clause found that names bots is in the **seller** terms, not in the shopper terms. Section 4.1 (p. 8) binds sellers ("Vendedor") and concerns the seller admin system: they may not use it to "extraer información por vías automatizadas, mediante bots, webcrawlers" or other tools Falabella did not provide. A web-search summary presented it as a general site ban; reading the document shows it is not.
   - source: https://comunicacion.falabella.com/TyC/2022/20221021-Terminos-Condiciones-Falabella.com.pdf
   - publisher: Falabella.com | pub_date: 2022-10-21 (from the file name) | confidence: high on the text, low on whether this version is current | class: P

2. **claim:** Section 4.2 of the same document also bars sellers from automated extraction that is intensive enough to affect server stability, that compromises security, or that takes customer personal data or other information needing the owner's authorization. It shows what Falabella objects to: load, security and personal data.
   - source: same PDF, p. 8 | publisher: Falabella.com | pub_date: 2022-10-21 | confidence: high | class: P

3. **claim:** Section 14.4 (p. 16) has sellers acknowledge that Falabella group brands, logos and promotional and graphic material belong to the group, and that use needs prior written authorization. Pages 1-20 of 26 were read; pages 21-26 were not.
   - source: same PDF | publisher: Falabella.com | pub_date: 2022-10-21 | confidence: high | class: P

4. **claim:** The falabella.com.pe terms page returned only its heading and empty list items (content appears to be rendered by JavaScript). Its shopper terms were **not read**, so nothing can be said about whether they mention automation.
   - source: https://www.falabella.com.pe/falabella-pe/page/terminos-y-condiciones
   - publisher: Falabella Peru | pub_date: unknown | confidence: high (that it was unreadable) | class: P

5. **claim:** Sodimac Peru terms were **not read**. The URL tried shows an "Error 404" body with a footer copyright notice. The URL was a guess by path pattern.
   - source: https://www.sodimac.com.pe/sodimac-pe/page/terminos-y-condiciones
   - publisher: Sodimac Peru | pub_date: unknown | confidence: high | class: P

6. **claim:** Tottus Peru terms were **not read**. The URL tried (same guessed pattern) returned HTTP 404.
   - source: https://www.tottus.com.pe/tottus-pe/page/terminos-y-condiciones
   - publisher: Tottus Peru | pub_date: unknown | confidence: high | class: P

### Feeds, affiliate programme, API

7. **claim:** The Falabella affiliate programme found (Creators F) is for Chile only, mentions no product feed or API (links are generated one product URL at a time in a web platform), and excludes Sodimac and Tottus products.
   - source: https://creators.falabella.com/publishers
   - publisher: Falabella Retail | pub_date: unknown | confidence: medium-high (fetch summary) | class: P

8. **claim:** Falabella's documented public API is the Seller Center API, for registered sellers managing their own catalogue, with a User ID and API key. It is not a way to read other sellers' or store prices.
   - source: https://developers.falabella.com/v600/reference
   - publisher: Falabella | pub_date: unknown | confidence: medium | class: S

9. **claim:** Third parties openly sell scrapers for Falabella prices in Chile, Peru and Colombia. This shows feasibility only, not permission.
   - source: https://apify.com/scrapers_lat/falabella-scraper
   - publisher: Apify (actor author) | pub_date: unknown | confidence: medium | class: S, T

### Peru legal and regulator position

10. **claim:** No Peruvian law or regulator statement that bans scraping as such was found. Commentary says the main risk is personal data (Ley 29733 applies even to published data), and separates facts such as a price from copying creative text and photos.
    - source: https://missyera.com/blog/web-scraping-que-es-para-que-sirve/ and https://ldxsoftware.com.pe/blog/web-scraping-que-es-y-usos-legales-peru/
    - publisher: private blogs | pub_date: unknown | confidence: low (search summary, law texts not read, attribution between the two blogs not checked) | class: S, T

11. **claim:** A BCRP (central bank) working paper analyzed about 4.5 million online prices collected by daily web scraping of a department store site, 2016-2020. It is a public precedent for price collection in Peru, not a legal ruling.
    - source: https://ideas.repec.org/p/rbp/wpaper/2020-018.html
    - publisher: BCRP | pub_date: 2020 (series number) | confidence: medium (search summary) | class: S

## Leads

- Get the shopper terms of the three .pe sites with a real browser, following the footer link on each (the pages need JavaScript; the guessed Sodimac and Tottus paths were wrong).
- Check each robots.txt (outside this brief, which allowed only terms/legal pages).
- Read Ley 29733 and its regulation, and Decreto Legislativo 822 (copyright, databases). Neither was retrieved: **unverified**.
- Practical posture suggested by findings 2 and 10 (an inference, not a source claim): one request at a time with pauses, public price data only, no account or login, no personal data (no review authors or seller contacts), no republishing of photos or descriptions.

## Could not find

- Any current shopper terms of Falabella, Sodimac or Tottus Peru.
- Any official product or price feed for Peru, or an affiliate programme covering Peru.
- Any Indecopi position on price scraping.
- Any Falabella group enforcement against price scraping. No search dedicated to enforcement was run, so this is weak evidence of absence.
