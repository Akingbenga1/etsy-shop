---
name: etsy-store-connect
description: >-
  Connect to the owner's Etsy shop and view or manage listings via the Etsy Open
  API v3. Use when the user asks to view Etsy listings, connect to their Etsy
  store, sync shop data, verify Etsy credentials, or work with Etsy shop
  inventory.
---

# Etsy Store Connect

Invokable workflow for Etsy marketplace access. Implementation artifacts live in [`etsy-shop/`](../../../etsy-shop/); read [`etsy-shop/AGENTS.md`](../../../etsy-shop/AGENTS.md) for layout and credential rules.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Valid API key + shared secret + OAuth tokens + shop ID | Authenticated REST calls | HTTP 200 with listing JSON |
| Missing or expired credentials | No silent failure | Named gap + guided re-auth |

## Access method

1. Run `GetDynamicTools` pattern `etsy`. If an MCP namespace exists, follow its schema.
2. Otherwise use **Etsy Open API v3** (default): base `https://api.etsy.com/v3/application`.
3. Browser fallback only when the user refuses API setup.

Every request needs the application key and shared secret. User-authorized requests also need a bearer token:

```http
x-api-key: {ETSY_API_KEY}:{ETSY_SHARED_SECRET}
Authorization: Bearer {ETSY_ACCESS_TOKEN}
```

## Credentials

Use secure environment secrets or gitignored local files:

- Preferred local file: `etsy-shop/.env.local` (copy from [`etsy-shop/.env.example`](../../../etsy-shop/.env.example))
- Alternative: `etsy-shop/config/credentials.local.json` (copy from [`etsy-shop/config/credentials.example.json`](../../../etsy-shop/config/credentials.example.json))
- Environment variables supplied by the host

The loader merges nonempty values per field, with `.env.local` taking precedence over the JSON file and the JSON file over the environment. Token values are loaded together as one grant. Rotated tokens are stored in the private state directory reported by `python3 shared/workflow.py storage`, and mirrored to an existing local credential file.

Never commit, log, or paste secrets into chat. If credentials are absent, run [First-time setup](#first-time-setup).

| Variable | Role |
|----------|------|
| `ETSY_API_KEY` | App keystring |
| `ETSY_SHARED_SECRET` | Required part of every API request header |
| `ETSY_ACCESS_TOKEN` | Bearer token (~1 h TTL) |
| `ETSY_REFRESH_TOKEN` | Rotating refresh token |
| `ETSY_SHOP_ID` | Numeric shop ID |
| `ETSY_REDIRECT_URI` | Registered HTTPS redirect URI |

## First-time setup

### 1. Etsy Developer app

User creates an app at https://www.etsy.com/developers/your-apps and records keystring and shared secret.

**Redirect URI must use `https://`.** Register an HTTPS callback in the Etsy app and set the same value as `ETSY_REDIRECT_URI`. For an automated callback, forward an HTTPS tunnel to port 3003, for example `ngrok http 3003`, using the path `/oauth/redirect`.

### 2. OAuth 2.0 + PKCE

Minimum scopes for listing read: `listings_r shops_r`. Creating or editing listings also needs `listings_w`. If the current grant is read-only, start authorization again so the user can approve listing write access.

```bash
python3 etsy-shop/scripts/oauth_connect.py start
```

This stores a ten-minute, single-use session containing the PKCE verifier and random state, and prints the authorization URL.

If using the callback server, start it in a separate terminal session:

```bash
python3 etsy-shop/scripts/oauth_callback_server.py
```

The user opens the authorization URL in their browser and approves access. Then run:

```bash
python3 etsy-shop/scripts/oauth_connect.py complete
```

If the registered redirect page is elsewhere, the user can supply the full redirect URL through standard input to `python3 etsy-shop/scripts/oauth_connect.py complete --redirect-stdin`, using a secure input mechanism.

The script exchanges the code, saves the tokens, and discovers the shop through `GET /users/me`, falling back to `GET /users/{user_id}/shops` when needed.

## Token refresh

```bash
python3 etsy-shop/scripts/refresh_token.py --if-needed
```

Omit `--if-needed` to force a refresh. `verify_connection.py` refreshes automatically on expiry or `401`. `--stay-on` is optional for a long-running local process; scheduled agents should refresh when needed at the start of each run.

Refreshes are serialized by a lock. If a refresh has an uncertain outcome, do not repeatedly submit the old refresh token. If Etsy returns `invalid_grant`, run the authorization flow again.

## View listings

```bash
python3 etsy-shop/scripts/verify_connection.py --list-listings --state active
```

This retrieves all pages. Individual listing:

```
GET /listings/{listing_id}?includes=Images,Inventory,Shop
```

Endpoint reference: [`etsy-shop/reference/api-endpoints.md`](../../../etsy-shop/reference/api-endpoints.md).

When providing a product to another skill, map `listing_id` to `subject.id`, `title` to `subject.name`, the listing URL to `subject.url`, the shop URL to `subject.collection_url`, and image URLs to `subject.media_urls`. To create a listing, use **`etsy-listing-create`**.

## Verification (required)

```bash
python3 etsy-shop/scripts/verify_connection.py
```

Do not report success unless exit code is `0` and output shows shop name + listing count.

## Checklist

1. Check for available credentials without printing their values.
2. Probe MCP; else use REST.
3. Run `verify_connection.py`.
4. Fetch listings; present title, listing_id, state, price, quantity, url.
5. On expired or rejected access token, use the automatic refresh or `refresh_token.py --if-needed`.
6. On failure, execute the matching setup step — ask the user only for browser or Developer Portal actions.
