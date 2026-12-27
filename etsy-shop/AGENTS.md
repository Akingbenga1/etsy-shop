# AGENTS.md — Etsy adapter

Adapter boundary for marketplace access. Domain-neutral logic must not live here.

## Layout

```
etsy-shop/
├── AGENTS.md
├── .env.example
├── config/
│   └── credentials.example.json
├── reference/
│   └── api-endpoints.md
└── scripts/
    ├── oauth_pkce.py
    ├── oauth_store.py
    ├── refresh_token.py
    └── verify_connection.py
```

## Agent skill

Workflow instructions for connecting and viewing listings live in the project skill **`etsy-store-connect`**. Invoke that skill by name or by asking to view Etsy listings.

This folder holds the **implementation artifacts** the skill references (templates, scripts, API notes).

## Credentials (Twelve-Factor)

| File | Committed | Purpose |
|------|-----------|---------|
| `.env.example` | Yes | Documented variable names only |
| `.env.local` | No | Local secrets (copy from example) |
| `config/credentials.example.json` | Yes | JSON schema template |
| `config/credentials.local.json` | No | Alternative local secrets store |

Load order for scripts: `etsy-shop/.env.local` → `etsy-shop/config/credentials.local.json` → process environment.

## Token refresh

```bash
python etsy-shop/scripts/refresh_token.py
python etsy-shop/scripts/refresh_token.py --if-needed
python etsy-shop/scripts/refresh_token.py --stay-on
```

The refresh script exchanges `ETSY_REFRESH_TOKEN` for a new access token and writes it back to `.env.local` or `credentials.local.json`. `verify_connection.py` refreshes once automatically on expiry or `401`. `--stay-on` keeps renewing before expiry until you stop it.

## Verification

```bash
python etsy-shop/scripts/verify_connection.py
```

Exit code `0` with shop name and listing count means the adapter is connected.

## API surface

Etsy Open API v3 only. Details: [`reference/api-endpoints.md`](reference/api-endpoints.md).
