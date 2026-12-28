---
name: tiktok-ads-upload
description: >-
  Connect a TikTok account and upload or publish promotional videos for Etsy
  shop marketing. Use when the user asks to post a UGC video, publish organic
  promotional content to TikTok, upload a video, or connect TikTok. Uses the
  PostPulse REST API and does not create paid Ads Manager campaigns.
---

# TikTok Promotional Video Upload

Publish promotional videos through the PostPulse REST API. Artifacts: [`tiktok-ads/`](../../../tiktok-ads/) — read [`tiktok-ads/AGENTS.md`](../../../tiktok-ads/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Ready media manifest + connected TikTok account | One recorded publication per media item and destination | PostPulse returns a schedule `id`; a receipt is saved and checked until final status |
| No TikTok connection | Guided connection | User completes PostPulse OAuth and connects TikTok |
| Missing or expired credentials | No silent failure | Named gap + guided OAuth or refresh |

## Access method

Use the **PostPulse REST API** (base `https://api.post-pulse.com`, auth `https://auth.post-pulse.com`). The helper [`tiktok-ads/scripts/postpulse.py`](../../../tiktok-ads/scripts/postpulse.py) loads credentials, refreshes tokens under a lock, and sends authenticated requests without printing secrets.

Credentials can come from secure environment variables or `tiktok-ads/.env.local` (copy from [`tiktok-ads/.env.example`](../../../tiktok-ads/.env.example)). Nonempty local values take precedence; rotated tokens persist in the shared private state directory. If credentials are missing, run [First-time setup](#first-time-setup). Never fall back to Higgsfield or browser automation.

This is not the Etsy REST API and does not use `etsy-shop/` credentials.

## First-time setup

1. Sign up at PostPulse and create an OAuth application in the Developer Portal to get `client_id` + `client_secret`; register an HTTPS redirect URI.
2. Run `python3 tiktok-ads/scripts/postpulse.py auth-start` and give the user the authorization URL. The request includes `offline_access`, which is required to receive a refresh token.
3. After the user authorizes, pass the full redirect URL through standard input using a secure input mechanism:

```bash
python3 tiktok-ads/scripts/postpulse.py auth-complete
```

The helper verifies the random state and ten-minute expiration, exchanges the code, and saves the tokens privately.

Existing connections authorized without `offline_access` must authorize again once.

## Token refresh

The helper refreshes tokens automatically before expiry and once after a `401`. To refresh explicitly:

```bash
python3 tiktok-ads/scripts/postpulse.py refresh
```

PostPulse rotates refresh tokens. Reusing an old refresh token revokes the token chain, so always use the helper. Refresh tokens expire after seven days without use or one year after the original login.

## Workflow

### 1. Account

Use the supplied run ID or create a run as described in **`shop-orchestration`**.

```bash
python3 tiktok-ads/scripts/postpulse.py accounts
```

Filter for platform `TIKTOK` and use the numeric `id` as `socialMediaAccountId`. Stop if `needsReauthorization` is true. If `attentionKind` is set, resolve the reported issue before publishing.

If no TikTok account is returned, ask the user to connect TikTok in PostPulse and check again. Save an optional default as `default_account_id` in `tiktok-ads/config/publish-defaults.local.json`.

### 2. Validate and ingest video

```bash
python3 shared/validation.py publishable-media <media.json>
```

Require `verification.status: "ready"`. For a legacy manifest, create a new manifest in the current format, fill the missing product and provenance fields, and run the validator with `--prepare-media`.

Before uploading, check existing operations and receipts for the same media checksum and destination. Also inspect legacy receipts in `tiktok-ads/output/` when migrating older work.

Upload the durable local copy:

```bash
python3 tiktok-ads/scripts/postpulse.py upload <asset.local_path>
```

Alternatively, import an HTTPS URL with `python3 tiktok-ads/scripts/postpulse.py import-url <url>`. Save the returned attachment in the run directory and reuse it if the run resumes.

### 3. Prepare and approve publication

Create `publication-identity.json`:

```json
{"destination": "tiktok:<numeric-account-id>", "media_sha256": "<asset.sha256>"}
```

Create `publication-content.json`:

```json
{
  "destination": "tiktok:<numeric-account-id>",
  "draft": false,
  "disclosures_complete": true,
  "manifest_path": "<absolute path to media.json>",
  "media_sha256": "<asset.sha256>",
  "payload": {
    "scheduledTime": "<future ISO 8601 time with timezone>",
    "isDraft": false,
    "publications": [
      {
        "socialMediaAccountId": 123,
        "platformSettings": {
          "type": "TIK_TOK",
          "privacyLevel": "PUBLIC_TO_EVERYONE",
          "disableDuet": true,
          "disableComments": false,
          "disableStitch": true,
          "brandContent": false,
          "brandOrganic": true,
          "aiContent": true,
          "hasUsageConfirmation": true
        },
        "posts": [
          {
            "content": "<caption>",
            "attachmentPaths": ["<uploaded attachment>"]
          }
        ]
      }
    ]
  }
}
```

Replace all placeholders and use the actual numeric account ID. Set `brandOrganic` when promoting the user's own shop and `brandContent` for paid partnerships. Set `aiContent` from `source.ai_generated`. Apply publishing defaults from [`config/publish-defaults.example.json`](../../../tiktok-ads/config/publish-defaults.example.json), overridden by local defaults.

Use [`templates/ad-caption.template.txt`](../../../tiktok-ads/templates/ad-caption.template.txt). Fill `shop_url` from `subject.collection_url`, falling back to `subject.url`. Resolve every placeholder before approval.

```bash
python3 shared/workflow.py prepare --run <run-id> --kind publication --identity <publication-identity.json> --content <publication-content.json>
```

If the operation already exists, inspect it and reuse or resume it. If its content differs from the requested publication, do not assume the existing publication satisfies the new request.

For the first publication in an interactive run, show the user the target account, video, caption, scheduled time, and disclosures. Record explicit approval:

```bash
python3 shared/workflow.py approve --operation <operation-id> --content <publication-content.json> --user-confirmed
```

After that approval, updated publication content and confirmed retries continue automatically. Unattended runs do not need a separate policy approval. In draft mode, set both `draft` and `payload.isDraft` to `true`.

### 4. Submit and record

```bash
python3 tiktok-ads/scripts/postpulse.py publish --operation <operation-id>
```

The helper revalidates media and approval, records submission intent, sends one request, and saves the receipt. Any successful 2xx response containing a schedule ID is accepted; PostPulse currently returns `200 OK`.

If the outcome is uncertain:

```bash
python3 tiktok-ads/scripts/postpulse.py reconcile --operation <operation-id>
```

Never blindly resubmit an uncertain publication. If reconciliation cannot establish the outcome, ask the user to check PostPulse.

### 5. Confirm publication

```bash
python3 tiktok-ads/scripts/postpulse.py check --operation <operation-id>
```

This reads `GET /v1/posts/{id}` and updates the operation and receipt. Poll with bounded backoff when the scheduled time has arrived. If the post is scheduled later, mark the publication stage `waiting` and check on the next run.

- `COMPLETED`: published; save the returned permalink.
- `SCHEDULED`, `AWAITING_MEDIA`, `IN_PROGRESS`: pending.
- `DRAFT`: draft saved; not published.
- `MEDIA_IMPORT_FAILED`: report the error and repair the existing schedule with `PATCH /v1/posts/{id}`.
- `FAILED` or `PARTIALLY_COMPLETED`: report the error and mark the stage failed.

A webhook can trigger an immediate check, but verify its authentication according to [PostPulse webhooks](https://post-pulse.com/webhooks) and confirm the current state through the API.

Record the receipt with `python3 shared/workflow.py stage --run <run-id> --stage publication --status <status> --artifact <receipt.json>`.

Full endpoint order: [`tiktok-ads/reference/publish-workflow.md`](../../../tiktok-ads/reference/publish-workflow.md).

## Checklist

1. Confirm PostPulse credentials are available without printing them.
2. Verify the TikTok account and its authorization status.
3. Validate the ready media manifest and upload or import it.
4. Check for an existing publication of the same media to the same destination.
5. Confirm target account, caption, scheduled time, and disclosures for the first interactive publication.
6. Submit through the publishing helper and save the receipt.
7. Report the post as live only after confirming publication.
