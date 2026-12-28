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
    ├── oauth_connect.py
    ├── oauth_callback_server.py
    ├── oauth_pkce.py
    ├── oauth_store.py
    ├── refresh_token.py
    ├── verify_connection.py
    └── create_listing.py
```

## Agent skill

Workflow instructions for connecting and viewing listings live in the project skill **`etsy-store-connect`**. Creating a listing from uploaded or generated images lives in **`etsy-listing-create`**.

## Credentials (Twelve-Factor)

| File | Committed | Purpose |
|------|-----------|---------|
| `.env.example` | Yes | Documented variable names only |
| `.env.local` | No | Local secrets (copy from example) |
| `config/credentials.example.json` | Yes | JSON schema template |
| `config/credentials.local.json` | No | Alternative local secrets store |

Load nonempty values per field in this order: `etsy-shop/.env.local` → `etsy-shop/config/credentials.local.json` → process environment. Load each set of tokens together from one source.

Rotated tokens are saved atomically under a lock in the private state directory shown by `python3 shared/workflow.py storage`. If a local credential file exists, the updated tokens are also mirrored there. Newly supplied credentials replace a previously saved grant.

## Token refresh

```bash
python3 etsy-shop/scripts/refresh_token.py
python3 etsy-shop/scripts/refresh_token.py --if-needed
python3 etsy-shop/scripts/refresh_token.py --stay-on
```

`verify_connection.py` refreshes automatically on expiry or `401`. Scheduled agents should use `--if-needed` at the beginning of a run.

## Verification

```bash
python3 etsy-shop/scripts/verify_connection.py
python3 etsy-shop/scripts/verify_connection.py --list-listings
python3 etsy-shop/scripts/create_listing.py profiles
```

Exit code `0` with shop name and listing count means the adapter is connected. Creating a listing requires listing write permission and a verified read-back of the listing ID and images.

## API surface

Etsy Open API v3 only. Every API request uses `x-api-key: {ETSY_API_KEY}:{ETSY_SHARED_SECRET}`. Details: [`reference/api-endpoints.md`](reference/api-endpoints.md).
