---
name: tiktok-ads-upload
description: >-
  Connect a TikTok account and upload or publish promotional videos for Etsy
  shop marketing. Use when the user asks to post a UGC video, publish organic
  promotional content to TikTok, upload a video, or connect TikTok. Uses the
  PostPulse REST API and does not create paid Ads Manager campaigns.
---

# TikTok Promotional Video Upload

Publish promotional videos through the PostPulse REST API. Artifacts: [`tiktok-ads/`](../../tiktok-ads/) — read [`tiktok-ads/AGENTS.md`](../../tiktok-ads/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Ready media manifest + connected TikTok account | Confirmed schedule submission | `POST /v1/posts` returns `201` with schedule `id`; a receipt is saved |
| No TikTok connection | Guided connection | User completes PostPulse OAuth and connects TikTok |
| Missing or expired credentials | No silent failure | Named gap + guided OAuth or refresh |

## Access method

Use the **PostPulse REST API** (base `https://api.post-pulse.com`, auth `https://auth.post-pulse.com`). Every request sends:

```http
Authorization: Bearer {POSTPULSE_ACCESS_TOKEN}
Content-Type: application/json
```

Credentials load from `tiktok-ads/.env.local` (copy from [`tiktok-ads/.env.example`](../../tiktok-ads/.env.example)); see [`tiktok-ads/AGENTS.md`](../../tiktok-ads/AGENTS.md). If `.env.local` is missing values, run [First-time setup](#first-time-setup). On `401`, [refresh the token](#token-refresh) and retry once. Never fall back to Higgsfield or browser automation.

This is not the Etsy REST API and does not use `etsy-shop/` credentials.

## First-time setup

1. Sign up at PostPulse and create an OAuth application in the Developer Portal to get `client_id` + `client_secret`; register a redirect URI.
2. Authorize (user browser), then copy the `code` from the redirect:

```
GET https://auth.post-pulse.com/authorize
  ?client_id={POSTPULSE_CLIENT_ID}
  &response_type=code
  &redirect_uri={POSTPULSE_REDIRECT_URI}
  &scope=postpulse-api/accounts.read%20postpulse-api/api%20postpulse-api/media.write%20postpulse-api/posts.read%20postpulse-api/posts.write%20postpulse-api/webhooks.write
  &state={csrf_token}
  &audience=https://api.post-pulse.com
```

3. Exchange the code for tokens:

```http
POST https://auth.post-pulse.com/oauth/token
Content-Type: application/json

{
  "grant_type": "authorization_code",
  "client_id": "{POSTPULSE_CLIENT_ID}",
  "client_secret": "{POSTPULSE_CLIENT_SECRET}",
  "code": "{authorization_code}",
  "redirect_uri": "{POSTPULSE_REDIRECT_URI}"
}
```

4. Persist `access_token`, `refresh_token`, and expiry to `tiktok-ads/.env.local`.

## Token refresh

On `401` or expired `POSTPULSE_TOKEN_EXPIRES_AT`:

```http
POST https://auth.post-pulse.com/oauth/token
Content-Type: application/json

{ "grant_type": "refresh_token", "client_id": "{POSTPULSE_CLIENT_ID}", "client_secret": "{POSTPULSE_CLIENT_SECRET}", "refresh_token": "{POSTPULSE_REFRESH_TOKEN}" }
```

Update `.env.local` and retry once.

## Workflow

### 1. Account

```
GET /v1/accounts → filter platform TIKTOK → note socialMediaAccountId (id)
```

If no TikTok account is returned:
- User completes PostPulse OAuth and connects TikTok in PostPulse
- Re-run `GET /v1/accounts`
- Save the selected non-secret `id` as `default_account_id` in `tiktok-ads/config/publish-defaults.local.json` (optional)

### 2. Validate and ingest video

Require a manifest satisfying [`contracts/publishable-media.schema.json`](../../contracts/publishable-media.schema.json) with `verification.status: "ready"`.

- Public URL: pass it directly as an `attachmentPaths` entry (PostPulse imports it), or import first via `POST /v1/media/upload/import` and poll `GET /v1/media/upload/import/{id}` until `state: "READY"`, then use the returned `s3Key`.
- Local file: `POST /v1/media/upload` (multipart) for small files, or `POST /v1/media/upload/urls` → PUT bytes → confirm for large files; use the returned `path`/`key`.

Do not pass Higgsfield media IDs to PostPulse; upload or import the actual media.

### 3. Confirm and schedule

```
GET /v1/accounts   → choose TikTok socialMediaAccountId
media upload/import → obtain s3 key or use a public URL
user confirms       → account, video, caption, schedule, disclosure
POST /v1/posts      → publications[].platformSettings.type "TIK_TOK" + posts[].attachmentPaths + scheduledTime
```

Copy [`tiktok-ads/config/publish-request.example.json`](../../tiktok-ads/config/publish-request.example.json) to a local request file. Use an ISO-8601 `scheduledTime`, including for an immediate post.

TikTok `platformSettings` supports `title`, `privacyLevel`, `disableDuet`, `disableComments`, `disableStitch`, `brandContent`, `brandOrganic`, `hasUsageConfirmation`. Record `promote_own_brand: true` for content promoting the user's Etsy shop and set the matching disclosure flags; never silently omit a required disclosure.

Caption template: [`tiktok-ads/templates/ad-caption.template.txt`](../../tiktok-ads/templates/ad-caption.template.txt).

Full endpoint order: [`tiktok-ads/reference/publish-workflow.md`](../../tiktok-ads/reference/publish-workflow.md).

### 4. Persist and verify

Create `tiktok-ads/output/{date}-{slug}-receipt.json` from [`publication-receipt.template.json`](../../tiktok-ads/templates/publication-receipt.template.json). Save the schedule `id` and complete provider response immediately.

`overallStatus: SCHEDULED` means accepted, not live. Report `accepted/scheduled`, not `live`, unless a `post.completed` webhook or a visible TikTok post confirms it.

## Checklist

1. Confirm `tiktok-ads/.env.local` has a valid `POSTPULSE_ACCESS_TOKEN` (refresh on `401`).
2. Verify a TikTok `socialMediaAccountId` via `GET /v1/accounts`.
3. Validate the ready media manifest and upload/import it into PostPulse storage.
4. Confirm target account, caption, scheduled time, and disclosure with user.
5. Call `POST /v1/posts` once and persist the returned schedule `id`/response.
6. Report accepted schedule honestly; verify live status only when webhook/post evidence exists.
