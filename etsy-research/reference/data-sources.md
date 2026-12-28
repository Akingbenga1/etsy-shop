# Research data sources

## Tier 1 — No user authorization

| Source | Method | Data |
|--------|--------|------|
| Etsy seller taxonomy | `GET /v3/application/seller-taxonomy/nodes` + `x-api-key: {ETSY_API_KEY}:{ETSY_SHARED_SECRET}` | Category IDs and hierarchy |
| Web search | Agent web search | Trend articles, seasonality, niche demand |
| Etsy marketplace (browser) | Search results pages | Visible prices, review counts, bestseller badges, search placement |
| Product discovery | Marketplace search when no product idea was given | Candidate listings and visible popularity signals; not exact sales |

## Tier 2 — Auth optional

| Source | Method | Data |
|--------|--------|------|
| Etsy Open API v3 | OAuth via `etsy-store-connect` | Your shop listings, views (if scopes allow) |
| Third-party SEO tools | User-provided exports | eRank, Marmalead CSVs → place in `output/imports/` |

## Tier 3 — Out of scope for this adapter

- Scraping at scale (rate limits, ToS)
- Private competitor shop backend data

## Report sections (standard)

1. Executive summary (3–5 bullets)
2. Keyword / demand signals
3. Price band analysis
4. Listing pattern analysis (titles, tags, photos)
5. Gaps and opportunities
6. Recommended next actions
