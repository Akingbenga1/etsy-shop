# Listings to social

Read the shop's existing listings, generate one promotional video for each selected listing, and publish each video.

This workflow calls existing skills. It does not change them. It does not create or edit listings.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Connected shop and optional listing selection | The current listing set is read from the shop | Each selected listing has an ID, title, URL, shop URL, and image URLs |
| One selected listing plus a complete creative brief for the current UTC day | One promotional video for that listing and day | Ready `media.json` whose subject is that listing |
| A later UTC day that generates another video for the same listing | A new brief whose style differs from that listing's previous day's brief | Hook type, gender, appearance, clothing, environment, tone, and body language differ |
| Ready media and a connected publication destination | One recorded publication per listing, destination, and day | Destination confirms publication for each selected listing |
| No listings, or a missing skill, fact, approval, or credential | Stop at the affected listing or stage | Named gap; completed listings keep their artifacts |

## Required skills

| Stage | Skill | Role |
|-------|-------|------|
| `shop` | `etsy-store-connect` | Confirm the shop and read existing listings |
| `generation-<listing-id>` | `ugc-higgsfield-generate` | Generate one promotional video for that listing |
| `publication-<listing-id>` | `tiktok-ads-upload` | Publish that listing's ready video through PostPulse and confirm the result |

Use **`shop-orchestration`** for the run record.

The `creative-<listing-id>` stage belongs to this workflow. It writes that listing's brief for the current UTC day from [`creative-variation.md`](../creative-variation.md).

## Inputs

Collect these before the matching stage. Do not invent product facts.

- Shop identity
- Listing selection: every active listing, or the listing IDs the user names
- Video choices required by `ugc-higgsfield-generate`, including duration and creator, applied per listing or shared when the user says they are shared
- Style range for gender, appearance, clothing, environment, tone, body language, and shot focus, applied per listing or shared when the user says they are shared
- Publication destination and caption facts required by `tiktok-ads-upload`

## Sequence

1. Start or resume a run with campaign key `listings-to-social:<shop-id>:<stable-request-key>:<utc-date>`.
2. Invoke `etsy-store-connect`, confirm the shop, and read the existing listings. Record stage `shop` only after the listing read succeeds.
3. If the shop has no selected listings, stop and report that gap.
4. For each selected listing, in listing-ID order:
   1. Map `listing_id` to `subject.id`, `title` to `subject.name`, the listing URL to `subject.url`, the shop URL to `subject.collection_url`, and image URLs to `subject.media_urls`.
   2. Complete stage `creative-<listing-id>` before any video generation, following [`creative-variation.md`](../creative-variation.md):
      1. If a saved creative brief for this listing and UTC day already exists, reuse that brief.
      2. Otherwise write that listing's `creative-brief.json` from the listing facts.
      3. On the first day for that listing, choose a truthful attention hook and fill every style factor.
      4. On a later day, change the hook type, gender, appearance, clothing, environment, tone, and body language from that listing's previous day's brief.
      5. Record stage `creative-<listing-id>` only after the brief validates, including the previous-day check when a prior brief exists.
   3. Invoke `ugc-higgsfield-generate` for that subject and confirmed creative brief. The generation prompt and character reference must match that brief's gender, appearance, clothing, environment, tone, and body language. Record stage `generation-<listing-id>` only after that listing's `media.json` is `ready`.
   4. Invoke `tiktok-ads-upload` with that manifest. Record stage `publication-<listing-id>` as `waiting` while the post is scheduled, and as `succeeded` only after the destination confirms publication.
5. Finish the run as `completed` only after stage `shop` and every selected listing's creative, generation, and publication stages have succeeded.

## Creative variation

- Follow [`creative-variation.md`](../creative-variation.md) for every promotional video this workflow generates.
- Compare each listing only with that same listing's previous day.
- The attention hook is one style factor. Also vary gender, appearance, clothing, environment, tone, and body language on a later day.
- An unattended later-day run continues only when each selected listing already has a saved style range and previous brief. If a listing lacks that record, stop that listing and report the gap.

## Approvals

- Ask before each paid video generation and each publication, unless a valid automation policy covers that action.
- A request to run this workflow does not by itself authorize spend or publication.
- After one requested video for a listing and day is viewable, keep that video. Follow the generation skill's retry rule.

## Resume

Reuse a succeeded listing stage when its artifacts still exist and remain valid. Do not create a second video or publication for the same listing identity, destination, and UTC day.

If one listing fails, keep the completed listings and continue only when the failure is isolated to that listing. Report every unfinished listing.

## Completion

The workflow is complete only when every selected listing has a ready video and a confirmed social publication for that day. A scheduled post remains `waiting`.
