# Free (no-key / free-key) data sources for a stdlib-only Python research tool, status as of 4 Dec 2026

Method note: WebFetch needed an approval nobody was there to give, and this container's curl proxy blocks almost every API host (only api.github.com got through). So the evidence comes from (a) official doc pages opened in a remote browser and (b) **live API calls made today (2026-12-04)** in that browser. Anything labelled "LIVE" was seen directly in a real response today. Anything labelled "prior knowledge, verify" was NOT re-checked this session. The report writer should treat those as unconfirmed.

## Q1. Scholarly sources: endpoints, page size, pagination, rate limits, key fields, key requirement

### Takeaway
The two biggest changes from 2024-era docs: **OpenAlex** now runs on a daily USD budget ($0.10/day with no key, $1/day with a free key). You need a key to follow cursors past page 1, and a search costs 10x a filter call. **Crossref's public (no-mailto) pool** allows only 1 req/s for queries, so `mailto` really matters (polite pool = 3 req/s, 3 concurrent). Semantic Scholar without a key is unreliable (an anonymous call got HTTP 429 today). arXiv, Europe PMC, PubMed, DOAJ, CORE (keyless search works), OpenCitations and Unpaywall all answered keyless today. DBLP sits behind an Anubis anti-bot wall when opened in a browser.

### Cited Findings

**OpenAlex** (docs: https://help.openalex.org/api/authentication/ ; pricing: https://help.openalex.org/access/example-costs/ ; paging: https://help.openalex.org/api/paging/)
- Casual use with no key still works. A free API key "raises your daily budget 10×" and "is required for cursor paging past the first page." — [OpenAlex Auth](https://help.openalex.org/api/authentication/)
- Daily budgets: no key = $0.10/day; free key = $1/day. The budget resets at midnight UTC. — [OpenAlex Example costs](https://help.openalex.org/access/example-costs/), [Auth](https://help.openalex.org/api/authentication/)
- Cost per 1,000 calls: singleton get by ID/DOI = **free**; list+filter = $0.10; `search` param or any `.search` filter = **$1**; group_by = $0.10 on a list or $1 on a search; `rerank=true` adds $1; semantic search = $1; content (PDF) download = $10. $1/day buys about 10,000 filter calls (1M results at per_page=100), about 1,000 searches (100k results), or unlimited singleton lookups. — [Example costs](https://help.openalex.org/access/example-costs/)
- Per-second limits: no key = 10 req/s (counted per IP); free key = 30 req/s (shared across all machines using the key). Searches with more than 5 AND/OR/NOT operators: 1/s with no key, 2/s with a free key. Semantic search: 1/s. The doc notes "Until 27 June 2026 every caller could send 100 requests per second". — [Auth](https://help.openalex.org/api/authentication/)
- New free accounts spend their first $1 at no more than $0.10 per 5 minutes. This applies to accounts made on or after 3 Nov 2026. — [Auth](https://help.openalex.org/api/authentication/)
- How to send the key: `?api_key=KEY` or the header `Authorization: Bearer KEY`. Agents can request a key with `POST https://api.openalex.org/api-keys` and a body `{"email": ...}`. The key works only after the email owner clicks the activation link. Placeholder or agent-named emails are refused. — [Auth](https://help.openalex.org/api/authentication/)
- Response headers: `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Credits-Used`, `X-RateLimit-Reset`. `GET /rate-limit?api_key=` is free. A 429 body carries a `reason`: requests_per_second / broad_boolean_query / wide_or_filter / semantic_search / daily_budget. — [Auth](https://help.openalex.org/api/authentication/)
- Paging: `per_page` default 25, max **100**. `per_page=200` still works as legacy behaviour but is deprecated. Basic paging is capped at page×per_page ≤ 10,000. Cursor paging starts with `cursor=*` and follows `meta.next_cursor`. Without a key, following next_cursor returns **401**. — [Paging](https://help.openalex.org/api/paging/)
- Other hard limits: at most 100 OR values per filter; `sample` max 10,000. — [Auth](https://help.openalex.org/api/authentication/)
- The data is CC0. The "polite pool via mailto" is not mentioned anywhere in the current auth doc; the key has replaced it. — [Auth](https://help.openalex.org/api/authentication/)
- The key requirement was announced as "API keys required starting Feb 13" (title only seen) — [openalex-users group](https://groups.google.com/g/openalex-users/c/rI1GIAySpVQ); a usage-based pricing post — [OpenAlex blog](https://blog.openalex.org/openalex-api-new-features-and-usage-based-pricing/). Note the conflict: the current docs (updated 29 Nov 2026) say keyless use **still works** at $0.10/day.

**Semantic Scholar Graph API** (overview: https://www.semanticscholar.org/product/api ; docs: https://api.semanticscholar.org/api-docs/)
- Most endpoints are public without authentication. They are rate-limited to "1000 requests per second shared among all unauthenticated users" and may be throttled further. Some endpoints require a key. The "introductory rate limit for an API key is 1 RPS on all endpoints." — [S2 API overview](https://www.semanticscholar.org/product/api)
- Getting a key means filling in a form (name, affiliation, 50+ word use description, estimated req/day). Academic, nonprofit and government users are prioritised; other requests are reviewed case by case. Keys inactive for about 60 days may be removed. — [S2 API overview form](https://www.semanticscholar.org/product/api)
- Services: Academic Graph, Recommendations, Datasets. Corpus size: 214M papers and 2.49B citations. — [S2 API overview](https://www.semanticscholar.org/product/api)
- LIVE: anonymous `GET /graph/v1/paper/search` and `/graph/v1/paper/search/bulk` both returned "Too Many Requests. Please wait and try again or apply for a key" today. — live call to https://api.semanticscholar.org/graph/v1/paper/search (2026-12-04)

**arXiv API** (ToU: https://info.arxiv.org/help/api/tou.html ; user manual: https://info.arxiv.org/help/api/user-manual.html)
- arXiv's own docs now call it the "legacy arXiv API". The rule is: "make no more than one request every three seconds, and limit requests to a single connection at a time," and this applies across all machines you control. — [arXiv API ToU](https://info.arxiv.org/help/api/tou.html)
- Metadata is CC0. Do not re-serve PDFs unless the licence permits it; link to the abstract page instead. — [arXiv API ToU](https://info.arxiv.org/help/api/tou.html)
- LIVE: `https://export.arxiv.org/api/query?search_query=all:"graph neural"&max_results=1&sortBy=submittedDate` returned Atom XML with `opensearch:totalResults` (12830), `startIndex`, `itemsPerPage`. Each entry has id, title, summary (the abstract), published/updated, authors, `arxiv:primary_category`, and a PDF link (`rel="related" title="pdf"`). No citation counts. — live call (2026-12-04)

**Crossref REST** (access: https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/ ; Retraction Watch: https://www.crossref.org/documentation/retrieve-metadata/retraction-watch/)
- No signup. There are three pools: Public (no ID), Polite (`mailto` param or in the User-Agent), and Metadata Plus (paid key). — [Crossref access](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/)
- Limits (per second / concurrency): **Public**: DOI lookup 5/1, filters & queries **1/1**. **Polite**: DOI lookup 10/3, filters & queries **3/3**. Plus: 150, no concurrency cap. Exceeding them returns 429; a manual block returns 403. Headers are `x-rate-limit-limit`, `x-rate-limit-interval`, `x-concurrency-limit`. Page last updated 2025-10-16. — [Crossref access](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/)
- LIVE: `GET https://api.crossref.org/works?query=...&rows=1&select=DOI,title,is-referenced-by-count,container-title,published,abstract&mailto=...` returned `total-results` (2,143,911 for "graph neural networks"), `is-referenced-by-count` (citations), `published.date-parts`, and a JATS `abstract` when the publisher deposited one. — live call (2026-12-04)
- LIVE (retractions): `GET https://api.crossref.org/works?filter=update-type:retraction` returned 82,384 notices. Each `update-to[]` entry has `type:"retraction"` and `source:"retraction-watch"` (plus a `record-id`) or `source:"publisher"`. So Retraction Watch data is queryable keylessly through Crossref. — live call (2026-12-04)

**Europe PMC REST** (docs: https://europepmc.org/RestfulWebService)
- LIVE: `GET https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=CRISPR AND OPEN_ACCESS:y&format=json&pageSize=1&cursorMark=*&resultType=lite` (API version 6.9) returned `hitCount`, `nextCursorMark`, `nextPageUrl`. Result fields include pmid, pmcid, doi, title, authorString, journalTitle, pubYear, pubType, **isOpenAccess**, **citedByCount**, hasPDF, inPMC, fullTextIdList, firstPublicationDate. No key needed. — live call (2026-12-04)

**PubMed E-utilities** (docs: https://www.ncbi.nlm.nih.gov/books/NBK25497/)
- LIVE: `esearch.fcgi?db=pubmed&term=crispr&retmode=json&retmax=1&usehistory=y` returned `count` (73,357), `idlist`, `webenv`, `querykey`, and the query translation. No key needed. — live call (2026-12-04)

**CORE v3** (docs: https://api.core.ac.uk/docs/v3)
- LIVE: `GET https://api.core.ac.uk/v3/search/works?q=graph neural&limit=1` worked **without a key** and redirected to `/v3/search/works/`. It returned `totalHits` (2,432,015), `limit`, `offset`, `searchId`, plus title, abstract, authors, yearPublished, publisher, doi, arxivId, citationCount, downloadUrl, sourceFulltextUrls, and links. `fullText` came back as "Not available for public API users." — live call (2026-12-04)

**DOAJ** (docs: https://doaj.org/api/docs)
- LIVE: `GET https://doaj.org/api/search/articles/{query}?pageSize=1` returned `total`, `page`, `pageSize`, `next`, `last`. The `next`/`last` links point to **`/api/v4/...`**, which is the current version. Records carry `bibjson` with title, abstract, year, journal (title, publisher, issns), author[] with affiliation, identifier[] (doi), link[] (fulltext URL), and subject. Everything in DOAJ is OA by definition. No key needed for search. — live call (2026-12-04)

**DBLP** (docs: https://dblp.org/faq/How+to+use+the+dblp+search+API.html)
- LIVE: in a browser, `https://dblp.org/search/publ/api?q=...&format=json&h=1` showed an "Anubis" anti-bot challenge page ("Making sure you're not a bot!", Anubis v1.27.0), not JSON. — live call (2026-12-04)

**OpenCitations Index v2** (docs: https://api.opencitations.net/index/v2)
- LIVE: `GET https://api.opencitations.net/index/v2/citation-count/doi:10.1038/nature12373` returned `[{"count":"1806"}]` with no token. Note the count is a string. — live call (2026-12-04)

**Unpaywall** (docs: https://unpaywall.org/products/api)
- LIVE: `GET https://api.unpaywall.org/v2/{doi}?email=...` returned `is_oa`, `oa_status` (e.g. "green"), `best_oa_location` {url, url_for_pdf, url_for_landing_page, host_type, version, license}, `oa_locations[]`, `journal_is_oa`, `journal_is_in_doaj`, `year`, `genre`, `title`, `z_authors`. Several sub-fields (`evidence`, `updated`) now read **"deprecated"**. `best_oa_location.url_for_pdf` can be null even when another location has a PDF, so scan all of `oa_locations[]`. — live call (2026-12-04)

### Inferences
- OpenAlex budget arithmetic: a 100+ paper harvest with no key costs about 2 search pages (per_page=100) = 20 credits = $0.002. That fits easily in the $0.10/day keyless budget. Use `select=` and `per_page=100`, and avoid cursor paging without a key (stay on page 1–N with `page=`, which is allowed up to 10,000 results).
- Crossref: always send `mailto=` (and a descriptive User-Agent). Otherwise queries are limited to 1/s with 1 concurrent connection.
- Semantic Scholar: build it as an optional enrichment step with exponential backoff and graceful 429 handling. Don't make it a primary source unless the user has a key. Fields worth requesting if it answers (prior knowledge, verify): `title,year,venue,citationCount,influentialCitationCount,tldr,openAccessPdf,externalIds,abstract`. Endpoints (prior knowledge, verify): `/graph/v1/paper/search` (offset/limit; limit ≤100; offset+limit ≤ 1000), `/graph/v1/paper/search/bulk` (token pagination, up to 1000 per call, sort support), `/recommendations/v1/papers/forpaper/{id}`, `/graph/v1/paper/{id}/citations`, `POST /graph/v1/paper/batch`.
- arXiv: sleep ≥3 s between calls and use one connection. `max_results` paging via `start` (prior knowledge: ≤2000 per call, ≤30,000 total; verify in the user manual).
- Retraction flagging: either take OpenAlex `is_retracted` (field exists in OpenAlex works; I did not get it in a live response here, so verify) or run a Crossref `filter=updates:{DOI}` check (prior knowledge, verify filter name) against `update-to` with type=retraction.
- PubMed rate limit without a key is (prior knowledge) 3 req/s, or 10 req/s with a free NCBI key. Use `esummary`/`efetch` with `webenv`+`query_key` for batches.

### Gaps
- I could not read the Semantic Scholar API docs (a single-page app) for exact max `limit`, the bulk token semantics, or which endpoints need a key. Those are from prior knowledge only.
- Not re-verified: Europe PMC max `pageSize` (prior knowledge: 1000), PubMed E-utilities rate limits and retmax (10,000), CORE keyless rate limits and free-key registration terms, DOAJ rate limit (prior knowledge: about 2 req/s), Unpaywall's 100k/day guidance, OpenCitations token recommendation, DBLP rate limits and whether a non-browser urllib User-Agent passes the Anubis wall.
- The full text of the OpenAlex Feb-13 announcement and blog post was not read; I only saw their titles.

## Q2. Non-paper sources: endpoints, limits, keys

### Takeaway
These work keyless today: GitHub search (30 req/min search bucket observed live), the Hacker News Algolia API, the Wikipedia Action API, the Devpost hackathon JSON, and World Bank. Reddit is blocked in this environment, and Reddit now gates API access behind the Responsible Builder Policy (Nov 2025). The Stack Exchange API and GDELT could not be reached from here. The **PatentsView API was paused on 20 March 2026** while it migrates to the USPTO Open Data Portal.

### Cited Findings
- **GitHub search** LIVE: `GET https://api.github.com/search/repositories?q=graph+neural&per_page=1` answered unauthenticated. Response headers were `X-Ratelimit-Limit: 30`, `X-Ratelimit-Resource: search`. Body had `total_count`, `incomplete_results`, `items[]` (full_name, etc.). — live curl (2026-12-04); docs https://docs.github.com/en/rest/search/search
- **Hacker News (Algolia)** LIVE: `GET https://hn.algolia.com/api/v1/search?query=graph neural&tags=story&hitsPerPage=1`, no key. Returns `hits[]` (title, url, author, points, num_comments, created_at, objectID), `nbHits`, `nbPages`, `page`, `hitsPerPage`. — live call (2026-12-04); docs https://hn.algolia.com/api
- **Wikipedia Action API** LIVE: `GET https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=...&format=json&srlimit=1`, no key. Returns `query.searchinfo.totalhits`, `query.search[]` (title, pageid, snippet, wordcount, timestamp) and `continue.sroffset` for paging. — live call (2026-12-04); docs https://www.mediawiki.org/wiki/API:Search
- **Devpost** LIVE (undocumented internal JSON): `GET https://devpost.com/api/hackathons?search=ai&page=1` returned `hackathons[]` with title, url, open_state, submission_period_dates, themes[], prize_amount (an HTML fragment), registrations_count, organization_name, submission_gallery_url. `meta.total_count` was 2503 and `per_page` was 9. — live call (2026-12-04)
- **World Bank Indicators API** LIVE: `GET https://api.worldbank.org/v2/country/IN/indicator/SP.POP.TOTL?format=json&per_page=1`, no key. Returns `[meta{page,pages,per_page,total,lastupdated}, rows[]]`. — live call (2026-12-04); docs https://datahelpdesk.worldbank.org/knowledgebase/articles/889392
- **Reddit**: `www.reddit.com/search.json` is on this environment's blocked-site list, so it could not be tested. — live attempt (2026-12-04). Reddit announced a "Responsible Builder Policy" on r/redditdev on 11 Nov 2025 (thread title seen) — [r/redditdev mirror](https://r.datuan.dev/r/redditdev/comments/1oug31u/introducing_the_responsible_builder_policy_new/nrxva1s/?context=3); policy page (title only) — [Reddit Help: Responsible Builder Policy](https://support.reddithelp.com/hc/articles/42728983564564)
- **Stack Exchange API**: the request came back "Blocked by egress policy" in this environment, so it is unverified. — live attempt (2026-12-04); docs https://api.stackexchange.com/docs
- **GDELT DOC 2.0**: `https://api.gdeltproject.org/api/v2/doc/doc?...mode=artlist&format=json` timed out ("upstream connect error ... connection timeout"). — live attempt (2026-12-04); docs https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
- **PatentsView**: "On March 20, PatentsView will migrate to the Open Data Portal (ODP)… some PatentsView functions—including search, APIs, visualizations, and support services—will pause temporarily starting March 20." Data downloads are on ODP (https://data.uspto.gov/bulkdata/datasets), with a transition guide at https://data.uspto.gov/support/transition-guidance/patentsview. — [USPTO bulletin, 18 Mar 2026](https://www.uspto.gov/subscription-center/2026/patentsview-migrating-uspto-open-data-portal-march-20). LIVE: `search.patentsview.org` failed to connect (ERR_TUNNEL_CONNECTION_FAILED). An earlier change ended the legacy PatentsView API in Feb 2025 in favour of PatentSearch API (title only) — [PatentsView](https://patentsview.org/data-in-action/support-legacy-api-end-february-2025-switch-patentsearch-api-now); rOpenSci "Breaking Release of the patentsview R Package" (10 Mar 2026, title only) — [rOpenSci](https://ropensci.org/blog/2026/03/10/patentsview-breaking-release/)

### Inferences
- GitHub unauthenticated search allows 30 req/min (observed). Paging is (prior knowledge) `per_page` ≤100 with `page`, and at most 1,000 results per query. A free personal token would raise the core limit, but the user prefers no paid add-ons, and a token is free anyway.
- Devpost's endpoint is undocumented and returns 9 per page. Treat it as fragile and scrape politely.
- For patents, Lens.org (prior knowledge: free API token on request for non-commercial use) or Google Patents pages are fallbacks while PatentsView's API is paused. Neither was verified.
- Enough non-paper resources (50+) can be gathered from GitHub (repos), HN (stories), Wikipedia (articles) and Devpost (hackathons/projects) alone, with no keys.

### Gaps
- Not verified this session: Stack Exchange quota (prior knowledge: 300 req/day per IP keyless, 10,000 with a free app key; `pagesize` ≤100; `backoff` field), Wikimedia REST rate guidance and its User-Agent requirement, Reddit's current unauthenticated `.json` behaviour, GDELT DOC limits (prior knowledge: `maxrecords` ≤250, 3-month window, about 1 request per 5 s), Product Hunt (prior knowledge: GraphQL v2, developer token required, non-commercial), data.gov.in (prior knowledge: free API key required), UN data APIs (UN SDG API / UNdata), and Lens API terms.

## Q3. Recent changes (2025–2026)

### Takeaway
OpenAlex: usage-based pricing, free keys, a 10x cut to the keyless budget, per-second limits lowered on 27 Jun 2026, and new-account pacing from 3 Nov 2026. Crossref: strict public-pool limits (doc dated Oct 2025). Semantic Scholar: key gating by application, with anonymous access throttled in practice. Reddit: Responsible Builder Policy (Nov 2025). PatentsView: API paused 20 Mar 2026 for the move to USPTO ODP. arXiv: its classic API is now labelled "legacy".

### Cited Findings
- OpenAlex per-second limits were 100 req/s for everyone until 27 June 2026. Now: 10 with no key, 30 with a free key. — [OpenAlex Auth](https://help.openalex.org/api/authentication/)
- OpenAlex new-account pacing applies to accounts made after 3 Nov 2026. — [OpenAlex Auth](https://help.openalex.org/api/authentication/)
- OpenAlex `per_page=200` is deprecated; 100 is the supported max. Cursor paging past page 1 needs a key (401 otherwise). — [OpenAlex Paging](https://help.openalex.org/api/paging/)
- Crossref public pool for queries is 1 req/s with concurrency 1; polite is 3/3. — [Crossref access](https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/)
- Semantic Scholar keys start at 1 RPS, applications are reviewed, and inactive keys are removed after about 60 days. — [S2 API](https://www.semanticscholar.org/product/api)
- arXiv calls the classic API the "legacy arXiv API". — [arXiv ToU](https://info.arxiv.org/help/api/tou.html)
- PatentsView API paused from 20 Mar 2026. — [USPTO](https://www.uspto.gov/subscription-center/2026/patentsview-migrating-uspto-open-data-portal-march-20)
- Reddit Responsible Builder Policy announced 11 Nov 2025 (title only). — [r/redditdev mirror](https://r.datuan.dev/r/redditdev/comments/1oug31u/introducing_the_responsible_builder_policy_new/nrxva1s/?context=3)
- Unpaywall responses now mark `evidence` and `updated` as "deprecated". — live call (2026-12-04)
- DOAJ search links now point to `/api/v4/`. — live call (2026-12-04)

### Inferences
- Recommended keyless primary stack for 100+ papers: OpenAlex (page-based, per_page=100, about $0.001 per search page) + Crossref polite + arXiv + Europe PMC/PubMed + CORE + DOAJ. Enrich with OpenCitations counts and Unpaywall OA links. Add Semantic Scholar only if a key exists or 429s are tolerated.
- Suggest the user get a free OpenAlex key (an email-activation flow; no payment). It unlocks cursor paging and $1/day. This fits the free-only constraint.

### Gaps
- Whether arXiv has published a new (non-legacy) search API, and what its endpoint is, was not found.
- I could not read the details of the Reddit policy (e.g. whether unauthenticated `.json` is still allowed for read-only research).
- I found no source on Semantic Scholar rate-limit changes in 2025–2026 beyond what the current overview page says.
