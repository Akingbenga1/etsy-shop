---
name: etsy-market-research
description: >-
  Research Etsy market trends, keywords, pricing, and competitor listings for
  product ideas. Use when the user asks for Etsy trend research, niche analysis,
  keyword research, competitor analysis, pricing research, or market reports for
  their shop. Separate from etsy-store-connect shop management.
---

# Etsy Market Research

Read-only research workflow. Artifacts: [`etsy-research/`](../../../etsy-research/) — read [`etsy-research/AGENTS.md`](../../../etsy-research/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Topic or keyword set | Structured research report | Markdown report and validated research brief |
| Vague topic | Clarified query brief | `research-queries.local.json` or inline brief before research |

## Not in scope

- Connecting to the user's shop (use **`etsy-store-connect`**)
- Creating or editing listings
- Claiming exact sales/revenue numbers from public data

## Workflow

### 1. Define brief

Use the run supplied by **`shop-orchestration`**, or create one with `python3 shared/workflow.py run-start --workflow etsy-market-research --key <key> --input <input.json>`.

Copy [`config/research-queries.example.json`](../../../etsy-research/config/research-queries.example.json) or confirm:
- topic, keywords, competitors, research_goals

For a scheduled run, use the saved research brief. If the topic or product is unresolved, mark the stage `waiting`.

### 2. Gather data (multi-source)

| Goal | Method |
|------|--------|
| Category IDs | `python3 etsy-research/scripts/fetch_taxonomy.py` |
| Marketplace signals | Web search + browser snapshot of Etsy search results |
| Trend context | Web search (seasonality, niche demand) |
| Own shop data | Only if user invokes `etsy-store-connect` separately or the orchestrated run includes that connection |

The taxonomy command saves complete JSON and prints its path. Reuse a saved taxonomy file when it is still current to reduce API requests.

Sources detail: [`reference/data-sources.md`](../../../etsy-research/reference/data-sources.md).

Metrics: [`reference/metrics-glossary.md`](../../../etsy-research/reference/metrics-glossary.md).

### 3. Analyze

Synthesize across sources. Separate **observed facts** from **inferences**. Note sample size and limitations.

### 4. Deliver report

Get output paths with:

```bash
python3 shared/workflow.py artifact --run <run-id> --name research-report.md
python3 shared/workflow.py artifact --run <run-id> --name research-brief.json
```

Write the report using the standard sections in data-sources.md.

If the research will feed another skill, fill [`templates/research-brief.template.json`](../../../etsy-research/templates/research-brief.template.json). Use a stable product identifier, such as the Etsy listing ID, and include the product URL, shop URL as `subject.collection_url`, and product image URLs when available. Obtain these from the user or from an authorized store-connect step. Do not invent product details.

```bash
python3 shared/validation.py research-brief <research-brief.json>
python3 shared/workflow.py stage --run <run-id> --stage research --status succeeded --artifact <research-report.md> --artifact <research-brief.json>
```

For standalone exploratory research without a specific product, save the report and mark the research stage succeeded with that report.

Present summary to user with link to full report.

## Checklist

1. Confirm research topic and goals — do not assume niche.
2. Use at least two data tiers when possible (taxonomy + search/marketplace).
3. Label estimates vs verified data.
4. Save report before claiming delivery.
5. Recommend concrete next actions (listing angles, keywords, price range).
6. Validate the structured handoff before invoking media generation.
