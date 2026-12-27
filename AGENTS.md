# AGENTS.md — Etsy Shop Project

Project-level instructions for AI agents working in this repository.

## What this repo is

A multi-adapter workspace for Etsy shop operations, market research, UGC ad creation, and TikTok publishing. Each adapter is independent; shared logic stays domain-neutral.

## Project structure

```
.
├── AGENTS.md
├── .gitignore
├── contracts/           # domain-neutral adapter handoff schemas
├── etsy-shop/           # store connect (OAuth, listings)
├── etsy-research/       # market trends & keyword research
├── ugc-higgsfield/    # UGC video generation (Higgsfield)
└── tiktok-ads/          # promotional TikTok post publish
```

## Adapters

| Folder | Skill | Invoke for |
|--------|-------|------------|
| [`etsy-shop/`](etsy-shop/) | `etsy-store-connect` | Connect shop, view listings |
| [`etsy-research/`](etsy-research/) | `etsy-market-research` | Trends, keywords, competitor research |
| [`ugc-higgsfield/`](ugc-higgsfield/) | `ugc-higgsfield-generate` | AI UGC ad videos |
| [`tiktok-ads/`](tiktok-ads/) | `tiktok-ads-upload` | Publish promotional posts via PostPulse |

Cross-adapter workflow: **`ugc-to-tiktok-pipeline`** generates a Higgsfield video, hands it off through [`contracts/publishable-media.schema.json`](contracts/publishable-media.schema.json), then publishes and verifies it on TikTok.

Each adapter has its own [`AGENTS.md`](etsy-shop/AGENTS.md) with layout and credential rules.

## Typical pipeline

```
etsy-market-research → ugc-higgsfield-generate → tiktok-ads-upload
                            \____________________________/
                              ugc-to-tiktok-pipeline
```

Research informs creative; UGC produces video; TikTok skill publishes an organic promotional post. Paid TikTok Ads Manager campaigns are not part of this pipeline.

## Agent configuration

- **This file (`AGENTS.md`)** — project orientation. Loaded at session start.

## Design contract (mandatory)

Before feature discussions or code changes, apply abstract-outcome framing:

1. Restate the capability contract (inputs, guarantees, observable outcomes).
2. Separate intent from instance — design for a class of cases, not one story.
3. Keep core logic domain-neutral; put backend- or format-specific code in adapters.
4. Verify observable outcomes, not only logs or self-reported status.

## Conventions

- Minimize scope — smallest correct change; match existing patterns.
- Do not commit unless explicitly asked.
- Do not create markdown docs the user did not request.
- Responses should be a list of statements; each statement no more than three sentences, unless the user asks to expand.

## Commands

```bash
python etsy-shop/scripts/refresh_token.py         # renew Etsy access token
python etsy-shop/scripts/refresh_token.py --stay-on  # keep Etsy access token fresh
python etsy-shop/scripts/verify_connection.py     # Etsy store connection
python etsy-research/scripts/fetch_taxonomy.py    # category taxonomy
```

## When stuck

- Re-read the relevant adapter `AGENTS.md` before proposing work.
- Prefer extending mechanisms over adding one-off special cases.
- Ask before assuming stack, vendor, or deployment choices not yet established in the repo.
