# AGENTS.md — Etsy Shop Project

Project-level instructions for AI agents working in this repository.

## What this repo is

A skill-based, directory-driven workspace for AI agent orchestration of Etsy shop operations, market research, UGC ad creation, and TikTok publishing. The agent coordinates the skills in `.cursor/skills/`; small helper scripts provide validation, credential handling, and persistent state. Each adapter is independent; shared logic stays domain-neutral.

## Project structure

```
.
├── AGENTS.md
├── .gitignore
├── .cursor/skills/      # agent workflows and orchestration
├── contracts/           # domain-neutral adapter handoff schemas
├── shared/              # domain-neutral state, storage, and validation helpers
├── tests/               # offline tests
├── etsy-shop/           # store connect (OAuth, listings)
├── etsy-research/       # market trends & keyword research
├── ugc-higgsfield/      # UGC video generation (Higgsfield)
├── tiktok-ads/          # promotional TikTok post publish
└── incident-mail/       # SMTP incident reports
```

## Adapters

| Folder | Skill | Invoke for |
|--------|-------|------------|
| [`etsy-shop/`](etsy-shop/) | `etsy-store-connect` | Connect shop, view listings |
| [`etsy-shop/`](etsy-shop/) | `etsy-listing-create` | Create a listing from uploaded or generated images |
| [`etsy-research/`](etsy-research/) | `etsy-market-research` | Product discovery, trends, keywords, competitor research |
| [`ugc-higgsfield/`](ugc-higgsfield/) | `ugc-higgsfield-generate` | AI UGC ad videos |
| [`tiktok-ads/`](tiktok-ads/) | `tiktok-ads-upload` | Publish promotional posts via PostPulse |
| [`incident-mail/`](incident-mail/) | `incident-email-report` | Email medium and critical run problems |

Cross-adapter workflow: **`shop-orchestration`** coordinates research, listing creation, generation, and publishing. **`ugc-to-tiktok-pipeline`** generates a Higgsfield video, hands it off through [`contracts/publishable-media.schema.json`](contracts/publishable-media.schema.json), then publishes and verifies it on TikTok.

Each adapter has its own `AGENTS.md` with layout and credential rules.

## Typical pipeline

```
etsy-market-research → etsy-listing-create → ugc-higgsfield-generate → tiktok-ads-upload
                                              \____________________________/
                                                ugc-to-tiktok-pipeline
```

When a run stops on a medium or critical problem, invoke **`incident-email-report`**. If no product is named, research first returns a discovery shortlist and waits for a choice. A ready research brief uses [`contracts/research-brief.schema.json`](contracts/research-brief.schema.json). If the chosen product is not already a shop listing, **`etsy-listing-create`** creates one from uploaded or generated images and saves [`contracts/shop-listing.schema.json`](contracts/shop-listing.schema.json). Later video and publishing steps use that shop listing. UGC produces video; TikTok skill publishes an organic promotional post and verifies its final status. Paid TikTok Ads Manager campaigns are not part of this pipeline.

## Agent configuration

- **This file (`AGENTS.md`)** — project orientation. Loaded at session start.
- Follow **`shop-orchestration`** for persistent runs, approvals, retries, and duplicate prevention.

## Design contract (mandatory)

Before feature discussions or code changes, apply abstract-outcome framing:

1. Restate the capability contract (inputs, guarantees, observable outcomes).
2. Separate intent from instance — design for a class of cases, not one story.
3. Keep core logic domain-neutral; put backend- or format-specific code in adapters.
4. Verify observable outcomes, not only logs or self-reported status.

## Conventions

- Minimize scope — smallest correct change; match existing patterns.
- Keep orchestration in agent skills; add helper scripts only for operations that need deterministic execution.
- Do not commit unless explicitly asked.
- Do not create markdown docs the user did not request.
- Responses should be a list of statements; each statement no more than three sentences, unless the user asks to expand.

## Commands

Use Python 3.10 or later. Media verification also requires FFmpeg's `ffprobe`.

```bash
python3 shared/workflow.py storage                         # show persistent state location
python3 shared/workflow.py run-list --open                 # list unfinished runs
python3 etsy-shop/scripts/oauth_connect.py start           # begin Etsy authorization
python3 etsy-shop/scripts/refresh_token.py --if-needed     # renew Etsy access token if needed
python3 etsy-shop/scripts/verify_connection.py             # Etsy store connection
python3 etsy-shop/scripts/create_listing.py profiles       # shipping and processing profiles
python3 etsy-research/scripts/fetch_taxonomy.py            # save complete category taxonomy
python3 shared/validation.py publishable-media <file>      # validate media handoff
python3 shared/validation.py shop-listing <file>           # validate listing handoff
python3 shared/validation.py creative-brief <file>         # validate a promotional creative brief
python3 shared/validation.py creative-brief <file> --previous <previous-file>  # confirm a new video's style change
python3 shared/validation.py creative-brief <file> --retry-of <saved-file>  # confirm a retry keeps the same style
python3 shared/creative_style.py previous --subject <subject-id>  # read the previous saved prompt and style
python3 shared/creative_style.py next --subject <subject-id> --base <brief.json> --hook-line <line> --out <brief.json>
python3 shared/creative_style.py save --run <run-id> --brief <brief.json> --prompt <prompt-file>
python3 incident-mail/scripts/report_incident.py connection # check SMTP report setup
python3 -m unittest discover -s tests -v                   # offline tests
```

## When stuck

- Re-read the relevant adapter `AGENTS.md` before proposing work.
- Prefer extending mechanisms over adding one-off special cases.
- Ask before assuming stack, vendor, or deployment choices not yet established in the repo.
