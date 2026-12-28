# Etsy Open API v3 — listing reference

Base: `https://api.etsy.com/v3/application`

## Required headers (authenticated)

```http
x-api-key: {ETSY_API_KEY}:{ETSY_SHARED_SECRET}
Authorization: Bearer {ETSY_ACCESS_TOKEN}
```

## Shop listings

```
GET /shops/{shop_id}/listings
```

| Query | Values |
|-------|--------|
| `state` | `active`, `draft`, `expired`, `sold_out` (comma-separated) |
| `limit` | 1–100 (default 25) |
| `offset` | Pagination start |
| `sort_on` | `created`, `price`, `updated`, `score` |
| `sort_order` | `asc`, `down` |
| `includes` | e.g. `Images,Shop` |

## Single listing

```
GET /listings/{listing_id}
```

Optional: `?includes=Images,Inventory,Shop`

## Create a draft listing

```
POST /shops/{shop_id}/listings
```

Requires `listings_w`. Body is `application/x-www-form-urlencoded`. Required fields: `quantity`, `title`, `description`, `price`, `who_made`, `when_made`, `taxonomy_id`. Drafts may omit shipping and processing profiles. A live physical listing needs `shipping_profile_id`, `readiness_state_id`, and at least one image.

## Upload a listing image

```
POST /shops/{shop_id}/listings/{listing_id}/images
```

Requires `listings_w`. Multipart field `image`, optional `rank`.

## Update a listing

```
PATCH /shops/{shop_id}/listings/{listing_id}
```

Requires `listings_w`. Set `state=active` to publish a draft.

## Shipping and processing profiles

```
GET /shops/{shop_id}/shipping-profiles
GET /shops/{shop_id}/readiness-state-definitions
```

## Batch listings

```
GET /listings/batch?listing_ids=1,2,3
```

## Shop profile

```
GET /shops/{shop_id}
```

## Current user and shops

```
GET /users/me
GET /users/{user_id}/shops
```

## Token endpoints (no bearer; use form body)

```
POST https://api.etsy.com/v3/public/oauth/token
```

| grant_type | Use |
|------------|-----|
| `authorization_code` | Initial connect (requires PKCE `code_verifier`) |
| `refresh_token` | Renew expired access token |

## Rate limits

Limits are configured per application and shown in the Etsy Developer Portal. Read `x-limit-per-second`, `x-limit-per-day`, and `x-remaining-today`. On `429`, honor `retry-after` and use bounded exponential backoff.

## Docs

https://developers.etsy.com/documentation/reference
