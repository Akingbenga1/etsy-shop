# Research to social listing

Create one shop listing from a researched product idea, then produce one promotional video and publish it.

This workflow calls existing skills. It does not change them.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Shop connection, research topic, and the listing facts the user confirms | One new listing for that product identity | Listing ID, URL, state, and image count confirmed by reading the listing back |
| Confirmed listing plus a complete creative brief | One promotional video for that listing | Ready `media.json` for the listing subject |
| A new video for the same listing | A new brief chosen from the previous saved prompt, style, and storyline | The new style and storyline are not the same as the previous saved record |
| A retry of the same generation | The confirmed brief, style, and storyline for that generation are reused | The retry keeps the same style and storyline |
| Ready media and a connected publication destination | One recorded publication for the generated video | Destination confirms publication |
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

The `creative` stage belongs to this workflow. It writes the generation brief from the listing, research, and [`creative-variation.md`](../creative-variation.md).

## Inputs

Collect these before the matching stage. Do not invent product facts.

- Shop identity
- Research topic or product direction
- Selected recommendation and confirmed product facts: title basis, materials, colors, personalization, price, quantity, and whether the listing stays a draft or goes live
- Listing image: an uploaded image, or a complete image brief for generation
- Video choices required by `ugc-higgsfield-generate`, including duration and creator
- Style range for gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, body language, and shot focus
- Story range of truthful storylines from the product facts
- Publication destination and caption facts required by `tiktok-ads-upload`

## Sequence

1. Start or resume a run with campaign key `research-to-social-listing:<stable-request-key>:<utc-date>`. For a manual request for another video on the same UTC day, use `research-to-social-listing:<stable-request-key>:<utc-date>:manual:<manual-request-key>`.
2. Invoke `etsy-store-connect` and confirm the shop. Record stage `shop` only after the connection check succeeds.
3. Look for a verified listing already created for this request key in an earlier run. If it exists and still reads back, reuse it and mark stage `listing` succeeded. Skip research when that listing already exists.
4. If no listing exists, invoke `etsy-market-research` for the topic. Save the report and, when a product can be handed forward, `research-brief.json`. Record stage `research` after the report exists.
5. Ask the user to select one recommendation and confirm the listing facts. Stop if those facts are incomplete.
6. Invoke `etsy-listing-create` with the confirmed facts and image. Record stage `listing` only after the listing is read back.
7. Map the created listing to the media subject: listing ID, title, listing URL, shop URL, and image URLs.
8. Complete the creative stage before any video generation, following [`creative-variation.md`](../creative-variation.md):
   1. If this is a retry of the same generation, reuse that generation's saved brief and style. Confirm it with `python3 shared/validation.py creative-brief <creative-brief.json> --retry-of <saved-creative-brief.json>`.
   2. If the run is automated and this listing already has a video for the current UTC day, reuse that day's brief and video.
   3. If the run is manual and a video already exists, start another video only when the user explicitly requests a new one.
   4. When step 1 or step 2 reuses a saved brief, record stage `creative` from that brief and skip a new style or storyline choice.
   5. When a new video is being generated, look up this listing's previous saved style and storyline with `python3 shared/creative_style.py previous --subject <listing-id>`. Read only the saved brief and prompt. Do not open the previous video.
   6. Write the base `creative-brief.json` from the listing, the research brief when it exists, the style range, and the story range.
   7. Write a truthful opening line for the attention hook. If a previous saved style exists, choose the next style and storyline at random with `python3 shared/creative_style.py next`. The new style must change complexion, wardrobe type, setting type, and delivery, and the new storyline must differ from the previous saved storyline, including when the new video is on the same UTC day.
   8. Write the five story beats for the chosen storyline. Each beat must add a catchy event, a surprise, visible proof, and the call to action, using only listing and research facts.
   9. Record stage `creative` only after the brief validates, including the previous-style and previous-storyline check when a prior saved record exists.
9. Invoke `ugc-higgsfield-generate` for the listing subject and the confirmed creative brief. The generation prompt and character reference must match that brief's gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, and body language. The prompt must follow the confirmed story beats in order. Save the brief and prompt with `python3 shared/creative_style.py save`. Record stage `generation` only after `media.json` is `ready` and the style record is saved.
10. Invoke `tiktok-ads-upload` with that manifest. Record stage `publication` as `waiting` while the post is scheduled, and as `succeeded` only after the destination confirms publication.
11. Finish the run as `completed` only after stages `shop`, `listing`, `creative`, `generation`, and `publication` have succeeded. Stage `research` must also have succeeded on the first listing run.

## Creative variation

- Follow [`creative-variation.md`](../creative-variation.md) for every promotional video this workflow generates.
- Read the previous saved prompt, style, and storyline for this listing. Do not open the previous video.
- Choose the next style at random from the wider saved range so complexion, wardrobe type, setting type, and delivery change.
- Choose the next storyline at random from the wider saved story range, then write richer beats with a catchy event and a surprise.
- A later video reuses the same listing. It does not create a second listing for the same request key.
- An unattended run keeps one video per listing and UTC day.
- An unattended later run continues only when a saved style range already exists. If a previous video exists, its saved brief and prompt must also exist. If none exists, stop and report that gap.
- A manual run may generate another new video only when the user explicitly requests that new video.

## Approvals

- Ask before the first paid image generation, the listing write, the paid video generation, and the publication, unless a valid automation policy covers that action.
- A request to run this workflow does not by itself authorize spend or publication.
- After one requested video is viewable, keep that video. A retry uses the same brief and style. Follow the generation skill's retry rule.

## Resume

Reuse a succeeded stage when its artifacts still exist and remain valid. Do not create a second listing for the same identity. An automated run does not create a second video or publication for the same identity and UTC day. A manual run creates another video only when the user explicitly requests a new one.

## Completion

The run is complete only when the listing read-back succeeds and the publication skill confirms the requested social post. A scheduled post remains `waiting`.
