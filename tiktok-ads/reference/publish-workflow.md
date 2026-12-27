# TikTok promotional-post workflow

Connector: PostPulse REST API — auth `https://auth.post-pulse.com`, API `https://api.post-pulse.com`. Docs: https://post-pulse.com/api-docs.

This workflow publishes organic promotional posts. Paid campaign creation, targeting, budget, and Ads Manager reporting require TikTok's Marketing API and are outside this adapter.

## Connector readiness

Before ingesting media, confirm a valid bearer token:

1. `tiktok-ads/.env.local` has `POSTPULSE_ACCESS_TOKEN` (and refresh fields).
2. `GET /v1/accounts` returns `200` (refresh the token on `401`).
3. A TikTok account appears in the accounts list.

If the token is missing or refresh fails, publication is unavailable — complete the OAuth flow in the `tiktok-ads-upload` skill.

## Endpoints (in order)

| Step | Call | Purpose |
|------|------|---------|
| 0 | PostPulse OAuth (`/authorize` → `/oauth/token`) | User connects TikTok and app obtains tokens |
| 1 | `GET /v1/accounts` | Find the connected TikTok `socialMediaAccountId` |
| 2 | `POST /v1/media/upload` \| `/urls` \| `/import` | Get media into PostPulse storage; obtain s3 key (or use a public URL) |
| 3 | user confirmation | Confirm account, video, caption, schedule, disclosure |
| 4 | `POST /v1/posts` | Submit the TikTok post; receive schedule `id` + `overallStatus` |

All requests send `Authorization: Bearer {POSTPULSE_ACCESS_TOKEN}` and `Content-Type: application/json` (media direct upload uses `multipart/form-data`).

## Media requirements

- Vertical ads: 9:16 preferred for TikTok feed.
- Consume a ready manifest satisfying `contracts/publishable-media.schema.json`.
- Public URL: pass directly in `attachmentPaths`, or `POST /v1/media/upload/import` then poll `GET /v1/media/upload/import/{id}` until `state: "READY"` and use `s3Key`.
- Local file: `POST /v1/media/upload` (small) or `POST /v1/media/upload/urls` → PUT bytes → confirm (large); use the returned `path`/`key`.
- Put media references in `publications[].posts[].attachmentPaths`.

## Required publication state

1. Copy `config/publish-request.example.json` to a local request file.
2. Select a TikTok `socialMediaAccountId` returned by `GET /v1/accounts`.
3. Populate caption, ISO-8601 `scheduled_time`, and commercial-content declarations.
4. Upload/import media and save its returned key (or set a public URL).
5. Set `user_confirmation.confirmed` only after explicit user confirmation.
6. Call `POST /v1/posts` once with `platformSettings.type: "TIK_TOK"`.
7. Save its response and schedule `id` to `output/{date}-{slug}-receipt.json`.

## TikTok platform settings

`platformSettings` for TikTok accepts:

```
{
  "type": "TIK_TOK",
  "title": "Video title",
  "privacyLevel": "PUBLIC_TO_EVERYONE" | "FOLLOWER_OF_CREATOR" | "MUTUAL_FOLLOW_FRIENDS" | "SELF_ONLY",
  "disableDuet": false,
  "disableComments": false,
  "disableStitch": false,
  "brandContent": false,
  "brandOrganic": false,
  "hasUsageConfirmation": true
}
```

- The target account must authorize PostPulse through OAuth.
- Promotional content may require TikTok's commercial-content disclosure via `brandContent`/`brandOrganic`.
- Never silently omit a required disclosure to make a request pass.

## Verification limit

`POST /v1/posts` returning `201` with `overallStatus: SCHEDULED` proves PostPulse accepted the schedule, not that TikTok published it. `AWAITING_MEDIA` means an imported URL is still processing (`pendingImports`).

Confirm live status through `post.completed`/`post.failed` webhooks, the PostPulse dashboard, or a visible TikTok post.

## Failure modes

| Signal | Action |
|--------|--------|
| `401 UNAUTHORIZED` | Refresh the token and retry once; if refresh fails, re-run OAuth |
| No TikTok account from `GET /v1/accounts` | Connect TikTok in PostPulse, then list again |
| Media import `FAILED_PERMANENT` | Inspect `errorCode`/`errorMessage`; fix source URL or re-upload |
| Upload rejected | Check MIME type, size, duration, and aspect ratio |
| `400 VALIDATION_ERROR` on `POST /v1/posts` | Check `socialMediaAccountId`, `attachmentPaths`, `platformSettings.type`, and `scheduledTime` |
| Schedule response ambiguous | Save response; do not blindly retry; check PostPulse |
| TikTok rejects later | Preserve receipt and report the provider/TikTok error |
