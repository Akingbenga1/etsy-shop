# TikTok promotional-post workflow

Connector: PostPulse REST API — auth `https://auth.post-pulse.com`, API `https://api.post-pulse.com`. Docs: https://post-pulse.com/api-docs.

This workflow publishes organic promotional posts. Paid campaign creation, targeting, budget, and Ads Manager reporting require TikTok's Marketing API and are outside this adapter.

## Connector readiness

Use `python3 tiktok-ads/scripts/postpulse.py` for authenticated requests. It refreshes tokens automatically and serializes refreshes.

1. `connection` reports whether tokens are present without revealing them.
2. `accounts` returns connected accounts. Check `needsReauthorization` and `attentionKind`.
3. If credentials are missing, complete OAuth with the `offline_access` scope.

## Endpoints (in order)

| Step | Call | Purpose |
|------|------|---------|
| 0 | PostPulse OAuth (`/authorize` → `/oauth/token`) | User connects TikTok and app obtains tokens |
| 1 | `GET /v1/accounts` | Find the connected TikTok `socialMediaAccountId` |
| 2 | `POST /v1/media/upload`, `POST /v1/media/upload/urls`, or `POST /v1/media/upload/import` | Get media into PostPulse storage |
| 3 | First interactive confirmation | Confirm account, video, caption, schedule, disclosure |
| 4 | `POST /v1/posts` | Submit the TikTok post; receive schedule `id` and `overallStatus` |
| 5 | `GET /v1/posts/{id}` | Check final publication status |

## Media requirements

- Vertical ads: 9:16 preferred for TikTok feed.
- Validate the manifest with `python3 shared/validation.py publishable-media <file>`.
- Prefer the durable local copy saved by media validation.
- Direct upload supports files up to 100 MB; the helper uses a pre-signed upload and confirmation for larger files.
- Public URLs can be imported with the helper's `import-url` command.
- Put media references in `publications[].posts[].attachmentPaths`.

## Required publication state

1. Create identity and content files as described in the `tiktok-ads-upload` skill.
2. Register them with `python3 shared/workflow.py prepare --kind publication ...`.
3. Record the first interactive approval. Later content updates, confirmed retries, and unattended runs continue automatically.
4. Submit with `python3 tiktok-ads/scripts/postpulse.py publish --operation <id>`.
5. Check with `python3 tiktok-ads/scripts/postpulse.py check --operation <id>`.

Always include a timezone in `scheduledTime`; PostPulse interprets timestamps without an offset as UTC.

## TikTok platform settings

```json
{
  "type": "TIK_TOK",
  "title": "Video title",
  "privacyLevel": "PUBLIC_TO_EVERYONE",
  "disableDuet": false,
  "disableComments": false,
  "disableStitch": false,
  "brandContent": false,
  "brandOrganic": true,
  "aiContent": true,
  "hasUsageConfirmation": true
}
```

Privacy can be `PUBLIC_TO_EVERYONE`, `FOLLOWER_OF_CREATOR`, `MUTUAL_FOLLOW_FRIENDS`, or `SELF_ONLY`, depending on the creator's account.

- The target account must authorize PostPulse through OAuth.
- Set `brandOrganic` for promotion of the user's own brand and `brandContent` for paid partnerships.
- Set `aiContent` to match the media manifest's `source.ai_generated`.
- Never silently omit a required disclosure to make a request pass.

## Verification limit

A successful 2xx response, currently `200 OK`, with an `id` means PostPulse accepted the schedule. `AWAITING_MEDIA` means an imported URL is still processing.

Poll `GET /v1/posts/{id}` until the target publication reaches a final state. Webhooks described at https://post-pulse.com/webhooks can trigger an earlier check.

## Failure modes

| Signal | Action |
|--------|--------|
| `401 UNAUTHORIZED` | Helper refreshes once and retries; reauthorize if refresh fails |
| No TikTok account from `GET /v1/accounts` | Connect it in PostPulse, then list again |
| Media import `FAILED_PERMANENT` | Check `errorCode` and `errorMessage`; fix the source before importing again |
| Upload rejected | Check MIME type, size, duration, and aspect ratio |
| `400 VALIDATION_ERROR` on `POST /v1/posts` | Correct the request and submit the updated content |
| `429` or transient read failure | Use bounded exponential backoff and honor `Retry-After` |
| Schedule response ambiguous | Run `postpulse.py reconcile --operation <id>`; do not blindly retry |
| TikTok rejects later | Preserve receipt and report the provider/TikTok error |
