# Listings to social

Read the shop's existing listings, generate one promotional video for each selected listing, and publish each video.

This workflow calls existing skills. It does not change them. It does not create or edit listings.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Connected shop and optional listing selection | The current listing set is read from the shop | Each selected listing has an ID, title, URL, shop URL, and image URLs |
| One selected listing plus creative choices | One promotional video for that listing identity | Ready `media.json` whose subject is that listing |
| Ready media and a connected publication destination | One recorded publication per listing and destination | Destination confirms publication for each selected listing |
| No listings, or a missing skill, fact, approval, or credential | Stop at the affected listing or stage | Named gap; completed listings keep their artifacts |

## Required skills

| Stage | Skill | Role |
|-------|-------|------|
| `shop` | `etsy-store-connect` | Confirm the shop and read existing listings |
| `generation-<listing-id>` | `ugc-higgsfield-generate` | Generate one promotional video for that listing |
| `publication-<listing-id>` | `tiktok-ads-upload` | Publish that listing's ready video through PostPulse and confirm the result |

Use **`shop-orchestration`** for the run record.

## Inputs

Collect these before the matching stage. Do not invent product facts.

- Shop identity
- Listing selection: every active listing, or the listing IDs the user names
- Video choices required by `ugc-higgsfield-generate`, including duration and creator, applied per listing or shared when the user says they are shared
- Publication destination and caption facts required by `tiktok-ads-upload`

## Sequence

1. Start or resume a run with campaign key `listings-to-social:<shop-id>:<stable-request-key>`.
2. Invoke `etsy-store-connect`, confirm the shop, and read the existing listings. Record stage `shop` only after the listing read succeeds.
3. If the shop has no selected listings, stop and report that gap.
4. For each selected listing, in listing-ID order:
   1. Map `listing_id` to `subject.id`, `title` to `subject.name`, the listing URL to `subject.url`, the shop URL to `subject.collection_url`, and image URLs to `subject.media_urls`.
   2. Invoke `ugc-higgsfield-generate` for that subject. Record stage `generation-<listing-id>` only after that listing's `media.json` is `ready`.
   3. Invoke `tiktok-ads-upload` with that manifest. Record stage `publication-<listing-id>` as `waiting` while the post is scheduled, and as `succeeded` only after the destination confirms publication.
5. Finish the run as `completed` only after stage `shop` and every selected listing's generation and publication stages have succeeded.

## Approvals

- Ask before each paid video generation and each publication, unless a valid automation policy covers that action.
- A request to run this workflow does not by itself authorize spend or publication.
- After one requested video for a listing is viewable, keep that video. Follow the generation skill's retry rule.

## Resume

Reuse a succeeded listing stage when its artifacts still exist and remain valid. Do not create a second video or publication for the same listing identity and destination.

If one listing fails, keep the completed listings and continue only when the failure is isolated to that listing. Report every unfinished listing.

## Completion

The workflow is complete only when every selected listing has a ready video and a confirmed social publication. A scheduled post remains `waiting`.
