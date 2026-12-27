# AGENTS.md — TikTok publishing adapter

Adapter for publishing promotional videos to TikTok through the PostPulse REST API. It does not generate media, create paid campaigns, or manage TikTok Ads Manager.

## Layout

```
tiktok-ads/
├── AGENTS.md
├── .env.example
├── config/
│   ├── publish-defaults.example.json
│   └── publish-request.example.json
├── reference/
│   └── publish-workflow.md
├── templates/
│   ├── ad-caption.template.txt
│   └── publication-receipt.template.json
├── assets/
│   └── .gitkeep
└── output/
    └── .gitkeep
```

## Agent skill

Invoke **`tiktok-ads-upload`** to connect a TikTok account and publish promotional videos. Invoke **`ugc-to-tiktok-pipeline`** to generate and publish in one coordinated workflow.

## Credentials (Twelve-Factor)

TikTok access is brokered by PostPulse via its REST API (OAuth 2.0). Secrets live only in gitignored files under `tiktok-ads/`.

| File | Committed | Purpose |
|------|-----------|---------|
| `.env.example` | Yes | Documented variable names only |
| `.env.local` | No | Local secrets (copy from example) |

Load order for callers: `tiktok-ads/.env.local` → process environment.

| Variable | Role |
|----------|------|
| `POSTPULSE_CLIENT_ID` | OAuth application ID |
| `POSTPULSE_CLIENT_SECRET` | OAuth token exchange |
| `POSTPULSE_REDIRECT_URI` | Registered redirect URI |
| `POSTPULSE_ACCESS_TOKEN` | Bearer token for API calls |
| `POSTPULSE_REFRESH_TOKEN` | Long-lived refresh |
| `POSTPULSE_TOKEN_EXPIRES_AT` | Access-token expiry |
| `POSTPULSE_AUTH_BASE` | `https://auth.post-pulse.com` |
| `POSTPULSE_API_BASE` | `https://api.post-pulse.com` |

Never commit, log, or paste secrets. Obtain tokens via the OAuth flow in the `tiktok-ads-upload` skill.

Use `GET /v1/accounts` to discover the non-secret TikTok `socialMediaAccountId`. Store an optional default as `default_account_id` in `config/publish-defaults.local.json`.

If credentials are missing or a call returns `401`, stop before publication and complete or refresh the OAuth flow. Do not use browser automation or the deprecated MCP as a substitute.

## Assets

Place ready-to-publish MP4/MOV files in `assets/` (large files should stay gitignored).

## Verification

Write a receipt from [`templates/publication-receipt.template.json`](templates/publication-receipt.template.json) to `output/{date}-{slug}-receipt.json`.

Observable success is a `201 Created` from `POST /v1/posts` with a schedule `id` and `overallStatus` (`SCHEDULED` or `AWAITING_MEDIA`). Save it in the receipt.

`SCHEDULED` means PostPulse accepted the schedule, not that TikTok published it. Confirm live status through `post.completed`/`post.failed` webhooks or a visible post URL before claiming live publication.

## Safety gates

- Show the target TikTok account, video, caption, and scheduled time before submission.
- Collect commercial-content disclosure and explicit user confirmation before `POST /v1/posts`.
- Keep PostPulse account connection and upload state separate from media generation.
