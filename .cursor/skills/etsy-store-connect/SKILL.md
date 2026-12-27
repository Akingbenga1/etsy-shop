---
name: etsy-store-connect
description: >-
  Connect to the owner's Etsy shop and view or manage listings via the Etsy Open
  API v3. Use when the user asks to view Etsy listings, connect to their Etsy
  store, sync shop data, verify Etsy credentials, or work with Etsy shop
  inventory.
---

# Etsy Store Connect

Invokable workflow for Etsy marketplace access. Implementation artifacts live in [`etsy-shop/`](../../etsy-shop/); read [`etsy-shop/AGENTS.md`](../../etsy-shop/AGENTS.md) for layout and credential rules.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Valid API key + OAuth tokens + shop ID | Authenticated REST calls | HTTP 200 with listing JSON |
| Missing or expired credentials | No silent failure | Named gap + guided re-auth |

## Access method

1. Run `GetDynamicTools` pattern `etsy`. If an MCP namespace exists, follow its schema.
2. Otherwise use **Etsy Open API v3** (default): base `https://api.etsy.com/v3/application`.
3. Browser fallback only when the user refuses API setup.

Every authenticated request needs both headers:

```http
x-api-key: {ETSY_API_KEY}
Authorization: Bearer {ETSY_ACCESS_TOKEN}
```

## Credentials

Secrets live in gitignored files under `etsy-shop/` only:

- Preferred: `etsy-shop/.env.local` (copy from [`etsy-shop/.env.example`](../../etsy-shop/.env.example))
- Alternative: `etsy-shop/config/credentials.local.json` (copy from [`etsy-shop/config/credentials.example.json`](../../etsy-shop/config/credentials.example.json))

Never commit, log, or paste secrets. If neither file exists, run [First-time setup](#first-time-setup).

| Variable | Role |
|----------|------|
| `ETSY_API_KEY` | App keystring |
| `ETSY_SHARED_SECRET` | OAuth token exchange |
| `ETSY_ACCESS_TOKEN` | Bearer token (~1 h TTL) |
| `ETSY_REFRESH_TOKEN` | Long-lived refresh |
| `ETSY_SHOP_ID` | Numeric shop ID |
| `ETSY_REDIRECT_URI` | Registered redirect URI |

## First-time setup

### 1. Etsy Developer app

User creates an app at https://www.etsy.com/developers/your-apps and records keystring and shared secret.

**Redirect URI must use `https://`** (Etsy rejects plain `http://localhost`). For local dev, use ngrok:

```bash
python etsy-shop/scripts/oauth_callback_server.py
ngrok http 3003
```

Register this exact callback in the Etsy app (Edit → Callback URLs):

```
https://YOUR-SUBDOMAIN.ngrok-free.app/oauth/redirect
```

Set the same value as `ETSY_REDIRECT_URI` in `etsy-shop/.env.local`.

### 2. OAuth 2.0 + PKCE

Minimum scopes for listing read: `listings_r shops_r`.

```bash
python etsy-shop/scripts/oauth_pkce.py
```

Open authorization URL (user browser):

```
https://www.etsy.com/oauth/connect
  ?response_type=code
  &redirect_uri={URL-encoded ETSY_REDIRECT_URI}
  &scope=listings_r%20shops_r
  &client_id={ETSY_API_KEY}
  &state={csrf_token}
  &code_challenge={code_challenge}
  &code_challenge_method=S256
```

Exchange code:

```http
POST https://api.etsy.com/v3/public/oauth/token
Content-Type: application/x-www-form-urlencoded

grant_type=authorization_code
&client_id={ETSY_API_KEY}
&redirect_uri={ETSY_REDIRECT_URI}
&code={authorization_code}
&code_verifier={code_verifier}
```

### 3. Shop ID

```
GET /users/me
GET /users/{user_id}/shops
```

Persist all values to `etsy-shop/.env.local`.

## Token refresh

On `401` or expired `ETSY_TOKEN_EXPIRES_AT`:

```bash
python etsy-shop/scripts/refresh_token.py
```

`verify_connection.py` does this once automatically. `--stay-on` keeps renewing before expiry until stopped. The script POSTs `grant_type=refresh_token` to `https://api.etsy.com/v3/public/oauth/token` and writes the new access token (and rotated refresh token, if returned) back to the local credential file. If refresh returns `invalid_grant`, run the full PKCE connect flow again.

## View listings

```
GET /shops/{ETSY_SHOP_ID}/listings?state=active&limit=25&offset=0
GET /listings/{listing_id}
```

Endpoint reference: [`etsy-shop/reference/api-endpoints.md`](../../etsy-shop/reference/api-endpoints.md).

## Verification (required)

```bash
python etsy-shop/scripts/verify_connection.py
```

Do not report success unless exit code is `0` and output shows shop name + listing count.

## Checklist

1. Confirm `etsy-shop/.env.local` or `credentials.local.json` exists.
2. Probe MCP; else use REST.
3. Run `verify_connection.py`.
4. Fetch listings; present title, listing_id, state, price, quantity, url.
5. On expired or rejected access token, run `refresh_token.py` (or rely on `verify_connection.py`'s one retry).
6. On failure, execute the matching setup step — ask the user only for browser or Developer Portal actions.
