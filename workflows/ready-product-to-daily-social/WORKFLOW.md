# Ready product to daily social

List one finished product that is not yet in the shop, then make one new promotional video for that listing each day and publish it.

This workflow calls existing skills. It does not change them. It does not start from market research. The seller already has the product ready.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Shop connection, seller product facts, and photos of the finished product | One new listing for that product identity | Listing ID, URL, state, and image count confirmed by reading the listing back |
| Confirmed listing plus a chosen creative source | One confirmed video brief before any video spend | Saved creative brief from the listing or from the seller interview |
| Confirmed listing, creative brief, and the current UTC day | One new promotional video for that listing and day on an automated run | Ready `media.json` for the listing subject |
| A new video for the same product | A new brief chosen from the previous saved prompt, style, and storyline | The new style and storyline are not the same as the previous saved record |
| A retry of the same generation | The confirmed brief, style, and storyline for that generation are reused | The retry keeps the same style and storyline |
| Ready media and a connected publication destination | One recorded publication for the generated video | Destination confirms publication |
| Missing skill, fact, photo, creative choice, approval, or credential | Stop at the affected stage | Named gap; completed artifacts kept |

## Required skills

| Stage | Skill | Role |
|-------|-------|------|
| `shop` | `etsy-store-connect` | Confirm the shop connection and later read the created listing |
| `listing` | `etsy-listing-create` | Create the listing from the seller's facts and photos |
| `generation` | `ugc-higgsfield-generate` | Generate one promotional video for the confirmed listing |
| `publication` | `tiktok-ads-upload` | Publish the ready video through PostPulse and confirm the result |

Use **`shop-orchestration`** for the run record. If `etsy-listing-create` is not present in `.cursor/skills/`, stop and report that gap.

The `creative` stage belongs to this workflow. It reads the confirmed listing or interviews the seller, then saves the generation brief used by generation.

## Inputs

Collect these before the matching stage. Do not invent product facts.

- Shop identity
- Stable product key for this finished product
- Seller product facts: title basis, description facts, materials, colors, personalization, price, quantity, category, who made it, when it was made, and whether the listing stays a draft or goes live
- Photos of the finished product supplied by the seller
- Shipping and processing profile when the listing should go live
- Creative source: listing ideas, or a seller style interview
- Video choices required by `ugc-higgsfield-generate`, including duration and creator
- Style range for gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, body language, and shot focus
- Story range of truthful storylines from the product facts
- Publication destination and caption facts required by `tiktok-ads-upload`

Use the seller's photos for the listing. Generate a listing image only when the seller asks for one.

## Sequence

1. Choose a stable product key. Start or resume a run with campaign key `ready-product-to-daily-social:<shop-id>:<product-key>:<utc-date>`. For a manual request for another video on the same UTC day, use `ready-product-to-daily-social:<shop-id>:<product-key>:<utc-date>:manual:<manual-request-key>`.
2. Invoke `etsy-store-connect` and confirm the shop. Record stage `shop` only after the connection check succeeds.
3. Look for a verified listing already created for this product key in an earlier run. If it exists and still reads back, reuse it and mark stage `listing` succeeded.
4. If no listing exists, collect the seller facts and photos, then invoke `etsy-listing-create`. Record stage `listing` only after the listing is read back.
5. Map the listing to the media subject: listing ID, title, listing URL, shop URL, and image URLs.
6. Complete the creative stage before any video generation, following [`creative-variation.md`](../creative-variation.md):
   1. If this is a retry of the same generation, reuse that generation's saved brief and style. Confirm it with `python3 shared/validation.py creative-brief <creative-brief.json> --retry-of <saved-creative-brief.json>`.
   2. If the run is automated and this product already has a video for the current UTC day, reuse that day's brief and video.
   3. If the run is manual and a video already exists, start another video only when the user explicitly requests a new one.
   4. When step 1 or step 2 reuses a saved brief, record stage `creative` from that brief and skip a new style or storyline choice.
   5. If no style range exists yet, ask the seller: take video ideas from this listing, or tell the style for this promotion.
   6. If the seller chooses the listing, read the listing title, description, photos, and other listing facts. Offer a short set of video ideas taken only from that listing. Wait for the seller to confirm or edit one idea.
   7. If the seller chooses to give the style, interview the seller for the video look, who appears, gender, appearance, complexion, clothing, wardrobe type, environment, setting type, opening line, tone, delivery, body language, what the video must show, the call to action, and the duration.
   8. When a new video is being generated, look up this listing's previous saved style and storyline with `python3 shared/creative_style.py previous --subject <listing-id>`. Read only the saved brief and prompt. Do not open the previous video.
   9. Write a truthful opening line for the attention hook. If no previous saved style exists, fill every style factor from the confirmed source and choose one truthful storyline. If a previous saved style exists, keep the saved style range unless the seller asks to change it, then choose the next style and storyline at random with `python3 shared/creative_style.py next`. The new style must change complexion, wardrobe type, setting type, and delivery, and the new storyline must differ from the previous saved storyline, including when the new video is on the same UTC day.
   10. Write the five story beats for the chosen storyline. Each beat must add a catchy event, a surprise, visible proof, and the call to action, using only listing or seller facts.
   11. Save `creative-brief.json` with the product key, creative source, period, style range, story range, confirmed style fields, and story beats. Record stage `creative` only after that brief validates, including the previous-style and previous-storyline check when a prior saved record exists.
7. Invoke `ugc-higgsfield-generate` for the listing subject and the confirmed creative brief. The generation prompt and character reference must match that brief's gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, and body language. The prompt must follow the confirmed story beats in order. Save the brief and prompt with `python3 shared/creative_style.py save`. Record stage `generation` only after `media.json` is `ready` and the style record is saved.
8. Invoke `tiktok-ads-upload` with that manifest. Record stage `publication` as `waiting` while the post is scheduled, and as `succeeded` only after the destination confirms publication.
9. Finish the run as `completed` only after stages `shop`, `listing`, `creative`, `generation`, and `publication` have succeeded.

## Creative choice

- Ask the creative-source question after the listing is confirmed and before the first generation.
- One confirmed source is enough to establish the style range. Do not start generation with an empty brief.
- Listing ideas must come from the created listing. Do not copy another shop's listing or photos.
- A wait for the creative choice, a listing idea, or interview answers is a normal pause.
- An unattended daily run continues only when a saved style range and, after the first day, a previous brief for this product key already exist. If none exists, stop and report that gap.

## Creative variation

- Follow [`creative-variation.md`](../creative-variation.md) whenever this workflow generates a video.
- Read the previous saved prompt, style, and storyline. Do not open the previous video.
- Choose the next style at random from the wider saved range so complexion, wardrobe type, setting type, and delivery change.
- Choose the next storyline at random from the wider saved story range, then write richer beats with a catchy event and a surprise.
- Manual and automated runs use the same variation rule.
- A manual run may generate another new video only when the user explicitly requests that new video.
- Reuse the same listing.

## Daily runs

- Each UTC day uses its own campaign key, so an automated run gets one new video and one new publication that day.
- A manual request for another video on the same UTC day uses its own manual request key.
- Reuse the same listing and, unless the seller asks for a change, the same style range and story range.
- Write a new creative brief for each new video.
- Do not create a second listing for the same product key.
- Do not create a schedule unless the seller requests one.

## Approvals

- Ask before the listing write, the first paid video generation, and the first publication, unless a valid automation policy covers that action.
- Ask before paid listing-image generation only when the seller requested a generated image.
- A request to run this workflow does not by itself authorize spend or publication.
- After one requested video is viewable, keep that video. A retry uses the same brief and style. Follow the generation skill's retry rule.

## Resume

Reuse a succeeded stage when its artifacts still exist and remain valid. Do not create a second listing for the same product key. An automated run does not create a second video or publication for the same product key and UTC day. A manual run creates another video only when the user explicitly requests a new one.

## Completion

The run is complete only when the listing read-back succeeds and the publication skill confirms the requested social post. A scheduled post remains `waiting`.
