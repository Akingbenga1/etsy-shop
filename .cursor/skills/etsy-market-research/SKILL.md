---
name: etsy-market-research
description: >-
  Research Etsy market trends, keywords, pricing, and competitor listings.
  When no product idea is given, first find products that appear to sell well
  on Etsy. Use for trend research, niche analysis, keyword research, competitor
  analysis, pricing research, product discovery, or market reports. Separate
  from etsy-store-connect shop management.
---

# Etsy Market Research

Read-only research workflow. Artifacts: [`etsy-research/`](../../../etsy-research/) — read [`etsy-research/AGENTS.md`](../../../etsy-research/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| No product idea | Discover candidate products from public marketplace signals | Report plus a validated discovery brief; wait for the user to choose |
| Topic or keyword set | Structured research report | Markdown report and validated ready brief |
| Vague topic with a chosen direction | Clarified query brief | `research-queries.local.json` or inline brief before deeper research |

## Not in scope

- Connecting to the user's shop (use **`etsy-store-connect`**)
- Creating or editing listings (use **`etsy-listing-create`**)
- Claiming exact sales or revenue numbers from public data
- Choosing a product for generation or publication without the user's selection

## Workflow

### 1. Define brief

Use the run supplied by **`shop-orchestration`**, or create one with `python3 shared/workflow.py run-start --workflow etsy-market-research --key <key> --input <input.json>`.

If the user did not name a product or topic, start in discovery mode. Do not stop and wait for a product idea first.

If the user named a product or topic, copy [`config/research-queries.example.json`](../../../etsy-research/config/research-queries.example.json) or confirm:
- topic, keywords, competitors, research_goals

For a scheduled run, use the saved research brief. If discovery already produced candidates and the user has not chosen one, keep the research stage `waiting`.

### 2. Discover products when none was named

Search the public marketplace for products that appear to sell well. Use at least two sources when possible:
- Category IDs from `python3 etsy-research/scripts/fetch_taxonomy.py`
- Web search and a browser snapshot of marketplace search results
- Visible signals such as bestseller badges, review counts, prices, and search placement

Do not invent products, prices, or sales figures. Label every signal as observed or inferred. State that public signals are not exact sales.

Save:
```bash
python3 shared/workflow.py artifact --run <run-id> --name research-report.md
python3 shared/workflow.py artifact --run <run-id> --name research-brief.json
```

Fill [`templates/product-discovery.template.json`](../../../etsy-research/templates/product-discovery.template.json). Each candidate needs a stable `id`, `name`, `url`, and at least one signal. Include price, shop URL, and image URLs when they are visible.

```bash
python3 shared/validation.py research-brief <research-brief.json>
python3 shared/workflow.py stage --run <run-id> --stage research --status waiting --artifact <research-report.md> --artifact <research-brief.json> --note "Waiting for the user to choose a product"
```

Present the shortlist and ask the user to choose one product. Do not start video generation or publishing from a discovery brief.

### 3. Gather data for a chosen product

| Goal | Method |
|------|--------|
| Category IDs | `python3 etsy-research/scripts/fetch_taxonomy.py` |
| Marketplace signals | Web search + browser snapshot of Etsy search results |
| Trend context | Web search (seasonality, niche demand) |
| Own shop data | Only if user invokes `etsy-store-connect` separately or the orchestrated run includes that connection |

The taxonomy command saves complete JSON and prints its path. Reuse a saved taxonomy file when it is still current to reduce API requests.

Sources detail: [`reference/data-sources.md`](../../../etsy-research/reference/data-sources.md).

Metrics: [`reference/metrics-glossary.md`](../../../etsy-research/reference/metrics-glossary.md).

### 4. Analyze

Synthesize across sources. Separate **observed facts** from **inferences**. Note sample size and limitations.

### 5. Deliver a ready brief

After the user chooses a product, or if they named one at the start, get output paths with:

```bash
python3 shared/workflow.py artifact --run <run-id> --name research-report.md
python3 shared/workflow.py artifact --run <run-id> --name research-brief.json
```

Write the report using the standard sections in data-sources.md.

Fill [`templates/research-brief.template.json`](../../../etsy-research/templates/research-brief.template.json) with `status: "ready"`. Use a stable product identifier, such as the listing ID, and include the product URL, shop URL as `subject.collection_url`, and product image URLs when available. Obtain these from the chosen candidate, the user, or an authorized store-connect step. Do not invent product details.

```bash
python3 shared/validation.py research-brief <research-brief.json>
python3 shared/workflow.py stage --run <run-id> --stage research --status succeeded --artifact <research-report.md> --artifact <research-brief.json>
```

For standalone exploratory research without a later handoff, save the report and mark the research stage succeeded with that report.

Present a summary to the user with a link to the full report.

If the chosen product is not already a listing in the user's shop, the next step is **`etsy-listing-create`**. A competitor listing in the research brief is a market example, not the shop product to promote.

## Checklist

1. If no product idea was given, discover candidate products first.
2. Confirm a chosen product before writing a ready brief — do not assume a niche or auto-select a candidate.
3. Use at least two data tiers when possible (taxonomy + search/marketplace).
4. Label estimates vs verified data. Do not claim exact sales.
5. Save the report before claiming delivery.
6. Recommend concrete next actions (listing angles, keywords, price range).
7. Validate the structured handoff. Pass only a `ready` brief onward. If the shop still needs a listing, create it before media generation.
