---
name: ugc-to-tiktok-pipeline
description: >-
  Generate a UGC marketing video with Higgsfield and publish it as a
  promotional TikTok post through a connected TikTok account. Use when the
  user asks for the complete generate-to-publish workflow or wants a
  Higgsfield UGC video automatically handed off to TikTok.
---

# UGC to TikTok Pipeline

Coordinate two independent adapters:

1. **`ugc-higgsfield-generate`** produces and verifies a video.
2. **`tiktok-ads-upload`** uses the PostPulse REST API to connect TikTok, upload the video, confirm choices, and schedule the promotional post.

The boundary between them is [`contracts/publishable-media.schema.json`](../../contracts/publishable-media.schema.json). Do not bypass it by copying incidental tool output between steps.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| UGC brief + authenticated Higgsfield + PostPulse-connected TikTok | One coordinated generation/publication attempt | Ready generation manifest + accepted PostPulse `POST /v1/posts` schedule receipt |
| Missing authentication or tool capability | Stop at the affected adapter | Named setup action; no false success |
| Interrupted publication | Resume by receipt IDs | Status check before any retry, preventing duplicate posts |

## Preconditions

1. Discover Higgsfield generation tools and confirm a valid PostPulse REST token in `tiktok-ads/.env.local`.
2. Authenticate Higgsfield if required.
3. Call `GET /v1/accounts`; complete PostPulse/TikTok OAuth until a TikTok account is returned.
4. Confirm the user understands this creates an organic promotional post, not a paid Ads Manager campaign.

Higgsfield must not connect TikTok or hold TikTok publication state. PostPulse must not generate the UGC video.

## Phase 1 — Generate

Follow **`ugc-higgsfield-generate`** exactly:

1. Complete the product/creative brief.
2. Load the live Higgsfield workflow instructions.
3. Upload/import product media.
4. Preflight and confirm generation cost.
5. Generate and verify the video is viewable.
6. Save `ugc-higgsfield/output/{date}-{slug}-manifest.json`.

Do not enter publication if the manifest is missing, invalid, or not `ready`.

## Phase 2 — Upload and prepare publication

Follow **`tiktok-ads-upload`** using the generation manifest:

1. Select the TikTok `socialMediaAccountId` returned by `GET /v1/accounts`.
2. Upload/import the manifest asset via PostPulse media endpoints (or pass a public URL).
3. Build a local publish request with the returned media key and an ISO-8601 scheduled time.
4. Show the user the video, account, caption, scheduled time, and commercial-content disclosure.

## Required confirmation boundary

Ask for explicit confirmation immediately before PostPulse `POST /v1/posts`. This confirmation cannot be inferred from the original generation request.

Do not publish if:

- promotional-content disclosure is unresolved;
- the target account is unclear;
- the scheduled time is unclear;
- the user has not confirmed the prepared post.

## Phase 3 — Schedule and record

1. Call PostPulse `POST /v1/posts` once with `platformSettings.type: "TIK_TOK"`.
2. Immediately save the returned schedule `id` and full response in `tiktok-ads/output/{date}-{slug}-receipt.json`.
3. Report the post as accepted/scheduled.
4. Report it as live only if a `post.completed` webhook fires or the post is independently confirmed.
5. On an ambiguous response, preserve it and check PostPulse before retrying to avoid duplicates.

## Failure isolation

| Failure | Resume point |
|---------|--------------|
| Generation failed | Regenerate; no publication state exists |
| Manifest invalid | Repair manifest; do not regenerate if asset is valid |
| TikTok absent from PostPulse accounts | Connect it in PostPulse; retain manifest |
| PostPulse rejects media | Re-upload from manifest URL/file |
| Schedule submitted but uncertain | Check saved response/PostPulse; never blindly resubmit |
| TikTok later rejects the post | Preserve receipt and return exact failure |

## Completion artifacts

- `ugc-higgsfield/output/{date}-{slug}-manifest.json`
- `tiktok-ads/config/{date}-{slug}-publish-request.local.json`
- `tiktok-ads/output/{date}-{slug}-receipt.json`

The automated pipeline is complete when the ready generation manifest and accepted PostPulse `POST /v1/posts` receipt exist. Live TikTok publication requires separate evidence via `post.completed`/`post.failed` webhooks or a visible post.
