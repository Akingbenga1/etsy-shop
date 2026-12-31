# Listings to social

Read the shop's existing listings, generate one promotional video for each selected listing, and publish each video.

This workflow calls existing skills. It does not change them. It does not create or edit listings.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Connected shop and optional listing selection | The current listing set is read from the shop | Each selected listing has an ID, title, URL, shop URL, and image URLs |
| One selected listing plus a complete creative brief | One promotional video for that listing | Ready `media.json` whose subject is that listing |
| A new video for the same listing | A new brief chosen from that listing's previous saved prompt, style, and storyline | The new style and storyline are not the same as the previous saved record |
| A retry of the same generation | The confirmed brief, style, and storyline for that generation are reused | The retry keeps the same style and storyline |
| Ready media and a connected publication destination | One recorded publication for each generated video | Destination confirms publication for each selected listing |
| No listings, or a missing skill, fact, approval, or credential | Stop at the affected listing or stage | Named gap; completed listings keep their artifacts |

## Required skills

| Stage | Skill | Role |
|-------|-------|------|
| `shop` | `etsy-store-connect` | Confirm the shop and read existing listings |
| `generation-<listing-id>` | `ugc-higgsfield-generate` | Generate one promotional video for that listing |
| `publication-<listing-id>` | `tiktok-ads-upload` | Publish that listing's ready video through PostPulse and confirm the result |

Use **`shop-orchestration`** for the run record.

The `creative-<listing-id>` stage belongs to this workflow. It writes that listing's brief for the current generation from [`creative-variation.md`](../creative-variation.md).

## Inputs

Collect these before the matching stage. Do not invent product facts.

- Shop identity
- Listing selection: every active listing, or the listing IDs the user names
- Video choices required by `ugc-higgsfield-generate`, including duration and creator, applied per listing or shared when the user says they are shared
- Style range for gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, body language, and shot focus, applied per listing or shared when the user says they are shared
- Story range of truthful storylines from the product facts, applied per listing
- Publication destination and caption facts required by `tiktok-ads-upload`

## Sequence

1. Start or resume a run with campaign key `listings-to-social:<shop-id>:<stable-request-key>:<utc-date>`. For a manual request for another video on the same UTC day, use `listings-to-social:<shop-id>:<stable-request-key>:<utc-date>:manual:<manual-request-key>`.
2. Invoke `etsy-store-connect`, confirm the shop, and read the existing listings. Record stage `shop` only after the listing read succeeds.
3. If the shop has no selected listings, stop and report that gap.
4. For each selected listing, in listing-ID order:
   1. Map `listing_id` to `subject.id`, `title` to `subject.name`, the listing URL to `subject.url`, the shop URL to `subject.collection_url`, and image URLs to `subject.media_urls`.
   2. Complete stage `creative-<listing-id>` before any video generation, following [`creative-variation.md`](../creative-variation.md):
      1. If this is a retry of the same generation, reuse that generation's saved brief and style. Confirm it with `python3 shared/validation.py creative-brief <creative-brief.json> --retry-of <saved-creative-brief.json>`.
      2. If the run is automated and this listing already has a video for the current UTC day, reuse that day's brief and video.
      3. If the run is manual and a video already exists, start another video only when the user explicitly requests a new one.
      4. When step 1 or step 2 reuses a saved brief, record stage `creative-<listing-id>` from that brief and skip a new style or storyline choice.
      5. When a new video is being generated, look up this listing's previous saved style and storyline with `python3 shared/creative_style.py previous --subject <listing-id>`. Read only the saved brief and prompt. Do not open the previous video.
      6. Write that listing's base `creative-brief.json` from the listing facts, style range, and story range.
      7. Write a truthful opening line for the attention hook. If a previous saved style exists, choose the next style and storyline at random with `python3 shared/creative_style.py next`. The new style must change complexion, wardrobe type, setting type, and delivery, and the new storyline must differ from the previous saved storyline, including when the new video is on the same UTC day.
      8. Write the five story beats for the chosen storyline. Each beat must add a catchy event, a surprise, visible proof, and the call to action, using only listing facts.
      9. Record stage `creative-<listing-id>` only after the brief validates, including the previous-style and previous-storyline check when a prior saved record exists.
   3. Invoke `ugc-higgsfield-generate` for that subject and confirmed creative brief. The generation prompt and character reference must match that brief's gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, and body language. The prompt must follow the confirmed story beats in order. Save the brief and prompt with `python3 shared/creative_style.py save`. Record stage `generation-<listing-id>` only after that listing's `media.json` is `ready` and the style record is saved.
   4. Invoke `tiktok-ads-upload` with that manifest. Record stage `publication-<listing-id>` as `waiting` while the post is scheduled, and as `succeeded` only after the destination confirms publication.
5. Finish the run as `completed` only after stage `shop` and every selected listing's creative, generation, and publication stages have succeeded.

## Creative variation

- Follow [`creative-variation.md`](../creative-variation.md) for every promotional video this workflow generates.
- Compare each listing only with that same listing's previous saved prompt, style, and storyline.
- Choose the next style at random from the wider saved range so complexion, wardrobe type, setting type, and delivery change.
- Choose the next storyline at random from the wider saved story range, then write richer beats with a catchy event and a surprise.
- An unattended run keeps one video per selected listing and UTC day.
- An unattended later run continues only when each selected listing already has a saved style range. If a previous video exists, its saved brief and prompt must also exist. If a listing lacks that record, stop that listing and report the gap.
- A manual run may generate another new video only when the user explicitly requests that new video.

## Approvals

- Ask before each paid video generation and each publication, unless a valid automation policy covers that action.
- A request to run this workflow does not by itself authorize spend or publication.
- After one requested video for a listing is viewable, keep that video. A retry uses the same brief and style. Follow the generation skill's retry rule.

## Resume

Reuse a succeeded listing stage when its artifacts still exist and remain valid. An automated run does not create a second video or publication for the same listing identity, destination, and UTC day. A manual run creates another video only when the user explicitly requests a new one.

If one listing fails, keep the completed listings and continue only when the failure is isolated to that listing. Report every unfinished listing.

## Completion

The workflow is complete only when every selected listing has a ready video and a confirmed social publication for the requested generation. A scheduled post remains `waiting`.
