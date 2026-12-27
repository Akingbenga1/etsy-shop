---
name: etsy-market-research
description: >-
  Research Etsy market trends, keywords, pricing, and competitor listings for
  product ideas. Use when the user asks for Etsy trend research, niche analysis,
  keyword research, competitor analysis, pricing research, or market reports for
  their shop. Separate from etsy-store-connect shop management.
---

# Etsy Market Research

Read-only research workflow. Artifacts: [`etsy-research/`](../../etsy-research/) — read [`etsy-research/AGENTS.md`](../../etsy-research/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Topic or keyword set | Structured research report | Markdown file in `etsy-research/output/` with summary, price band, patterns, actions |
| Vague topic | Clarified query brief | `research-queries.local.json` or inline brief before research |

## Not in scope

- Connecting to the user's shop (use **`etsy-store-connect`**)
- Creating or editing listings
- Claiming exact sales/revenue numbers from public data

## Workflow

### 1. Define brief

Copy [`config/research-queries.example.json`](../../etsy-research/config/research-queries.example.json) or confirm:
- topic, keywords, competitors, research_goals

### 2. Gather data (multi-source)

| Goal | Method |
|------|--------|
| Category IDs | `python etsy-research/scripts/fetch_taxonomy.py` |
| Marketplace signals | Web search + browser snapshot of Etsy search results |
| Trend context | Web search (seasonality, niche demand) |
| Own shop data | Only if user invokes `etsy-store-connect` separately |

Sources detail: [`reference/data-sources.md`](../../etsy-research/reference/data-sources.md).

Metrics: [`reference/metrics-glossary.md`](../../etsy-research/reference/metrics-glossary.md).

### 3. Analyze

Synthesize across sources. Separate **observed facts** from **inferences**. Note sample size and limitations.

### 4. Deliver report

Write to `etsy-research/output/{YYYY-MM-DD}-{slug}-research.md` with standard sections (see data-sources.md).

Present summary to user with link to full report.

## Checklist

1. Confirm research topic and goals — do not assume niche.
2. Use at least two data tiers when possible (taxonomy + search/marketplace).
3. Label estimates vs verified data.
4. Save report to `output/` before claiming delivery.
5. Recommend concrete next actions (listing angles, keywords, price range).
