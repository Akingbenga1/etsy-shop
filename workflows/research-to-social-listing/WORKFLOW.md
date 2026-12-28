# Research to social listing

Create one shop listing from a researched product idea, then produce one promotional video and publish it.

This workflow calls existing skills. It does not change them.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Shop connection, research topic, and the listing facts the user confirms | One new listing for that product identity | Listing ID, URL, state, and image count confirmed by reading the listing back |
| Confirmed listing plus creative choices for the video | One promotional video for that listing | Ready `media.json` for the listing subject |
| Ready media and a connected publication destination | One recorded publication | Destination confirms publication |
| Missing skill, fact, approval, or credential | Stop at the affected stage | Named gap; completed artifacts kept |

## Required skills

| Stage | Skill | Role |
|-------|-------|------|
| `shop` | `etsy-store-connect` | Confirm the shop connection and later supply the live listing subject |
| `research` | `etsy-market-research` | Find and rank product ideas for the shop |
| `listing` | `etsy-listing-create` | Generate or accept the listing image and create the listing |
| `generation` | `ugc-higgsfield-generate` | Generate one promotional video for the created listing |
| `publication` | `tiktok-ads-upload` | Publish the ready video through PostPulse and confirm the result |

Use **`shop-orchestration`** for the run record. If `etsy-listing-create` is not present in `.cursor/skills/`, stop and report that gap.

## Inputs

Collect these before the matching stage. Do not invent product facts.

- Shop identity
- Research topic or product direction
- Selected recommendation and confirmed product facts: title basis, materials, colors, personalization, price, quantity, and whether the listing stays a draft or goes live
- Listing image: an uploaded image, or a complete image brief for generation
- Video choices required by `ugc-higgsfield-generate`, including duration and creator
- Publication destination and caption facts required by `tiktok-ads-upload`

## Sequence

1. Start or resume a run with campaign key `research-to-social-listing:<stable-request-key>`.
2. Invoke `etsy-store-connect` and confirm the shop. Record stage `shop` only after the connection check succeeds.
3. Invoke `etsy-market-research` for the topic. Save the report and, when a product can be handed forward, `research-brief.json`. Record stage `research` after the report exists.
4. Ask the user to select one recommendation and confirm the listing facts. Stop if those facts are incomplete.
5. Invoke `etsy-listing-create` with the confirmed facts and image. Record stage `listing` only after the listing is read back.
6. Map the created listing to the media subject: listing ID, title, listing URL, shop URL, and image URLs.
7. Invoke `ugc-higgsfield-generate` for that subject. Record stage `generation` only after `media.json` is `ready`.
8. Invoke `tiktok-ads-upload` with that manifest. Record stage `publication` as `waiting` while the post is scheduled, and as `succeeded` only after the destination confirms publication.
9. Finish the run as `completed` only after stages `shop`, `research`, `listing`, `generation`, and `publication` have succeeded.

## Approvals

- Ask before the first paid image generation, the listing write, the paid video generation, and the publication, unless a valid automation policy covers that action.
- A request to run this workflow does not by itself authorize spend or publication.
- After one requested video is viewable, keep that video. Follow the generation skill's retry rule.

## Resume

Reuse a succeeded stage when its artifacts still exist and remain valid. Do not create a second listing, video, or publication for the same identity.

## Completion

The workflow is complete only when the listing read-back succeeds and the publication skill confirms the social post. A scheduled post remains `waiting`.
