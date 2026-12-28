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
├── scripts/
│   └── postpulse.py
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

TikTok access is brokered by PostPulse via its REST API (OAuth 2.0). Supply secrets through secure environment variables or gitignored local files.

| File | Committed | Purpose |
|------|-----------|---------|
| `.env.example` | Yes | Documented variable names only |
| `.env.local` | No | Local secrets (copy from example) |

Nonempty values in `tiktok-ads/.env.local` override process environment values. Rotated tokens are stored in the private state directory reported by `python3 shared/workflow.py storage`.

| Variable | Role |
|----------|------|
| `POSTPULSE_CLIENT_ID` | OAuth application ID |
| `POSTPULSE_CLIENT_SECRET` | OAuth token exchange |
| `POSTPULSE_REDIRECT_URI` | Registered HTTPS redirect URI |
| `POSTPULSE_ACCESS_TOKEN` | Bearer token for API calls |
| `POSTPULSE_REFRESH_TOKEN` | Rotating refresh token; requires `offline_access` |
| `POSTPULSE_TOKEN_EXPIRES_AT` | Access-token expiry |
| `POSTPULSE_AUTH_BASE` | `https://auth.post-pulse.com` |
| `POSTPULSE_API_BASE` | `https://api.post-pulse.com` |

Never commit, log, or paste secrets. Obtain tokens via the OAuth flow in the `tiktok-ads-upload` skill.

Use `python3 tiktok-ads/scripts/postpulse.py accounts` to discover the non-secret TikTok `socialMediaAccountId`. Store an optional default as `default_account_id` in `config/publish-defaults.local.json`.

If credentials are missing or authorization is revoked, stop before publication and complete the OAuth flow. Do not use browser automation or the deprecated MCP as a substitute.

## Assets

Place ready-to-publish MP4/MOV files in `assets/` or the persistent run storage. Large files should stay gitignored.

## Verification

Publish through `python3 tiktok-ads/scripts/postpulse.py publish --operation <operation-id>`. The helper saves a receipt in the persistent run directory.

A successful 2xx response from `POST /v1/posts`, currently `200 OK`, with a schedule `id` means PostPulse accepted the request. Check `GET /v1/posts/{id}` with `python3 tiktok-ads/scripts/postpulse.py check --operation <operation-id>` to confirm final publication.

## Safety gates

- Show the target TikTok account, video, caption, scheduled time, and disclosures before submission.
- Collect commercial-content and AI-content disclosures.
- Require explicit user confirmation before the first interactive publication. Content updates, confirmed retries, and unattended runs continue automatically.
- Keep PostPulse account connection and upload state separate from media generation.
