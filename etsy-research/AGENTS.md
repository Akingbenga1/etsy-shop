# AGENTS.md — Etsy market research adapter

Adapter for trend and competitor research on Etsy. Read-only research — separate from `etsy-shop/` store connection.

## Layout

```
etsy-research/
├── AGENTS.md
├── .env.example
├── config/
│   └── research-queries.example.json
├── reference/
│   ├── data-sources.md
│   └── metrics-glossary.md
├── scripts/
│   └── fetch_taxonomy.py
├── templates/
│   ├── product-discovery.template.json
│   └── research-brief.template.json
└── output/
    └── .gitkeep
```

## Agent skill

Invoke **`etsy-market-research`** to discover candidate products when none was named, or to run keyword, category, or competitor research and produce a report and a structured research brief.

## Credentials

| Source | Credentials | When |
|--------|-------------|------|
| Taxonomy API | `ETSY_API_KEY` and `ETSY_SHARED_SECRET` in `etsy-research/.env.local` or the environment | Category tree |
| Authenticated shop data | Use `etsy-store-connect` skill separately | Your own shop metrics |
| Browser / web search | None | Marketplace search, trends, competitors |

Nonempty local values override environment values. Copy `config/research-queries.example.json` → `config/research-queries.local.json` for saved keyword sets.

## Output

Get unique output paths from `python3 shared/workflow.py artifact --run <run-id> --name <filename>`. Save `research-report.md` and `research-brief.json` conforming to [`contracts/research-brief.schema.json`](../contracts/research-brief.schema.json). Use `status: "discovery"` for a shortlist and `status: "ready"` only after a product is chosen.

The adapter's `output/` directory remains available for legacy reports and imported data. Do not commit `.local` config or secrets.
