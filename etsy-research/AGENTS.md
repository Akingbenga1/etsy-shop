# AGENTS.md — Etsy market research adapter

Adapter for trend and competitor research on Etsy. Read-only research — separate from `etsy-shop/` store connection.

## Layout

```
etsy-research/
├── AGENTS.md
├── config/
│   └── research-queries.example.json
├── reference/
│   ├── data-sources.md
│   └── metrics-glossary.md
├── scripts/
│   └── fetch_taxonomy.py
└── output/
    └── .gitkeep
```

## Agent skill

Invoke **`etsy-market-research`** to run keyword, category, or competitor research and produce a report in `output/`.

## Credentials

| Source | Credentials | When |
|--------|-------------|------|
| Public taxonomy API | Optional `ETSY_API_KEY` in `etsy-research/.env.local` | Category tree only |
| Authenticated shop data | Use `etsy-store-connect` skill separately | Your own shop metrics |
| Browser / web search | None | Marketplace search, trends, competitors |

Copy `config/research-queries.example.json` → `config/research-queries.local.json` for saved keyword sets.

## Output

Reports go to `output/` as `{date}-{topic}-research.md`. Do not commit `.local` config or secrets.
