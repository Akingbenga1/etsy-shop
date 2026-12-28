---
name: ugc-to-tiktok-pipeline
description: >-
  Generate a UGC marketing video with Higgsfield and publish it as a
  promotional TikTok post through a connected TikTok account. Use when the
  user asks for the complete generate-to-publish workflow or wants a
  Higgsfield UGC video automatically handed off to TikTok.
---

# UGC to TikTok Pipeline

Coordinate independent adapters using **`shop-orchestration`**:

1. **`ugc-higgsfield-generate`** produces and verifies a video.
2. **`tiktok-ads-upload`** uploads the video, obtains approval, schedules the promotional post, and checks publication.

If the user also requests market research, or gives no product idea, run **`etsy-market-research`** first. If research returns a discovery shortlist, wait for the user to choose a product. If the chosen product is not already a shop listing, run **`etsy-listing-create`** and pass only a verified [`shop-listing`](../../../contracts/shop-listing.schema.json) into generation. Pass only a ready [`research-brief`](../../../contracts/research-brief.schema.json) for audience and creative direction.

The media boundary is [`contracts/publishable-media.schema.json`](../../../contracts/publishable-media.schema.json). Do not bypass it by copying incidental tool output between steps.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Shop listing or UGC brief + authenticated Higgsfield + PostPulse-connected TikTok | One coordinated, resumable generation and publication | Ready media manifest + confirmed TikTok publication |
| Missing authentication or tool capability | Stop at the affected adapter | Named setup action; no false success |
| Interrupted operation | Resume from persistent run and operation records | No duplicate generation or publication |

## Preconditions

1. Start or resume a run with `python3 shared/workflow.py run-start`, as described in **`shop-orchestration`**.
2. Discover Higgsfield generation tools and run `python3 tiktok-ads/scripts/postpulse.py connection`.
3. Authenticate the required services if needed.
4. Run `python3 tiktok-ads/scripts/postpulse.py accounts` and select an available TikTok account.
5. Confirm the user understands this creates an organic promotional post, not a paid Ads Manager campaign.

Higgsfield must not connect TikTok or hold TikTok publication state. PostPulse must not generate the UGC video.

## Phase 1 — Generate

Follow **`ugc-higgsfield-generate`** with the run ID. Reuse an existing completed generation when resuming. After one UGC video is viewable, hand that first video forward immediately. Do not start a replacement generation or quality retry unless a human has approved it after a detailed explanation of why. In an automated or unattended run, allow no retry and send that first video to publication immediately.

Validate the resulting manifest:

```bash
python3 shared/validation.py publishable-media <media.json>
```

Do not enter publication if the manifest is missing, invalid, or not `ready`.

## Phase 2 — Prepare publication

Follow **`tiktok-ads-upload`** with the same run ID and manifest. The publishing skill selects the account, uploads the media, prepares the caption and disclosures, and records approval.

## Required confirmation boundary

Ask for explicit confirmation of the first prepared publication in an interactive run. After that approval, content updates and confirmed retries continue automatically. Unattended runs do not need a separate policy approval. The original generation request alone does not authorize the first publication.

Do not publish if:

- commercial or AI-content disclosure is unresolved;
- the target account is unclear;
- the scheduled time is unclear or has passed;
- the first interactive publication has not been confirmed, and the run is not unattended.

## Phase 3 — Schedule and verify

Submit using `python3 tiktok-ads/scripts/postpulse.py publish --operation <operation-id>`.

Check the result using `python3 tiktok-ads/scripts/postpulse.py check --operation <operation-id>`. If the post is scheduled for later, save the run as `waiting`; subsequent runs check outstanding publications.

## Failure isolation

| Failure | Resume point |
|---------|--------------|
| Generation failed or uncertain | Inspect the recorded generation operation and provider job before any retry |
| A UGC video already completed | Use that first video. Retry only after a detailed explanation and explicit human approval. Automated runs never retry and send the first video to publication immediately. |
| Manifest invalid | Repair manifest; do not regenerate if asset is valid |
| TikTok absent from PostPulse accounts | Connect it in PostPulse; retain manifest |
| PostPulse rejects media | Re-upload from manifest URL/file and update the prepared publication |
| Schedule submitted but uncertain | Run `postpulse.py reconcile`; never blindly resubmit |
| TikTok later rejects the post | Preserve receipt and return exact failure |

## Completion artifacts

All artifacts are stored in the run directory returned by `python3 shared/workflow.py artifact`:

- `listing.json` when a shop listing was created
- `media.json`
- `publication-identity.json` and `publication-content.json`
- `publication-<operation-prefix>.json`

The run is complete only when TikTok publication is confirmed. An accepted schedule remains `waiting`.
