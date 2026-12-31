# Ready product to daily social

List one finished product that is not yet in the shop, then make one new promotional video for that listing each day and publish it.

This workflow calls existing skills. It does not change them. It does not start from market research. The seller already has the product ready.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Shop connection, seller product facts, and photos of the finished product | One new listing for that product identity | Listing ID, URL, state, and image count confirmed by reading the listing back |
| Confirmed listing plus a chosen creative source | One confirmed video brief before any video spend | Saved creative brief from the listing or from the seller interview |
| Confirmed listing, creative brief, and the current UTC day | One new promotional video for that listing and day | Ready `media.json` for the listing subject |
| A later UTC day for the same product | A new brief whose style differs from the previous day's brief | Hook type, gender, appearance, clothing, environment, tone, and body language differ |
| Ready media and a connected publication destination | One recorded publication for that day | Destination confirms publication |
| Missing skill, fact, photo, creative choice, approval, or credential | Stop at the affected stage | Named gap; completed artifacts kept |

## Required skills

| Stage | Skill | Role |
|-------|-------|------|
| `shop` | `etsy-store-connect` | Confirm the shop connection and later read the created listing |
| `listing` | `etsy-listing-create` | Create the listing from the seller's facts and photos |
| `generation` | `ugc-higgsfield-generate` | Generate one promotional video for the confirmed listing |
| `publication` | `tiktok-ads-upload` | Publish the ready video through PostPulse and confirm the result |

Use **`shop-orchestration`** for the run record. If `etsy-listing-create` is not present in `.cursor/skills/`, stop and report that gap.

The `creative` stage belongs to this workflow. It reads the confirmed listing or interviews the seller, then saves the day's brief used by generation.

## Inputs

Collect these before the matching stage. Do not invent product facts.

- Shop identity
- Stable product key for this finished product
- Seller product facts: title basis, description facts, materials, colors, personalization, price, quantity, category, who made it, when it was made, and whether the listing stays a draft or goes live
- Photos of the finished product supplied by the seller
- Shipping and processing profile when the listing should go live
- Creative source: listing ideas, or a seller style interview
- Video choices required by `ugc-higgsfield-generate`, including duration and creator
- Style range for gender, appearance, clothing, environment, tone, body language, and shot focus
- Publication destination and caption facts required by `tiktok-ads-upload`

Use the seller's photos for the listing. Generate a listing image only when the seller asks for one.

## Sequence

1. Choose a stable product key. Start or resume a run with campaign key `ready-product-to-daily-social:<shop-id>:<product-key>:<utc-date>`.
2. Invoke `etsy-store-connect` and confirm the shop. Record stage `shop` only after the connection check succeeds.
3. Look for a verified listing already created for this product key in an earlier run. If it exists and still reads back, reuse it and mark stage `listing` succeeded.
4. If no listing exists, collect the seller facts and photos, then invoke `etsy-listing-create`. Record stage `listing` only after the listing is read back.
5. Map the listing to the media subject: listing ID, title, listing URL, shop URL, and image URLs.
6. Complete the creative stage before any video generation, following [`creative-variation.md`](../creative-variation.md):
   1. If a saved creative brief for this product key and UTC day already exists, reuse that brief.
   2. If no style range exists yet, ask the seller: take video ideas from this listing, or tell the style for this promotion.
   3. If the seller chooses the listing, read the listing title, description, photos, and other listing facts. Offer a short set of video ideas taken only from that listing. Wait for the seller to confirm or edit one idea.
   4. If the seller chooses to give the style, interview the seller for the video look, who appears, gender, appearance, clothing, environment, opening line, tone, body language, what the video must show, the call to action, and the duration.
   5. On the first day, choose a truthful attention hook and fill every style factor from the confirmed source.
   6. On a later day, keep the saved style range unless the seller asks to change it. Change the hook type, gender, appearance, clothing, environment, tone, and body language from the previous day's brief.
   7. Save `creative-brief.json` with the product key, creative source, period, style range, and confirmed style fields. Record stage `creative` only after that brief validates, including the previous-day check when a prior brief exists.
7. Invoke `ugc-higgsfield-generate` for the listing subject and the confirmed creative brief. The generation prompt and character reference must match that brief's gender, appearance, clothing, environment, tone, and body language. Record stage `generation` only after `media.json` is `ready`.
8. Invoke `tiktok-ads-upload` with that manifest. Record stage `publication` as `waiting` while the post is scheduled, and as `succeeded` only after the destination confirms publication.
9. Finish the day's run as `completed` only after stages `shop`, `listing`, `creative`, `generation`, and `publication` have succeeded.

## Creative choice

- Ask the creative-source question after the listing is confirmed and before the first generation.
- One confirmed source is enough to establish the style range. Do not start generation with an empty brief.
- Listing ideas must come from the created listing. Do not copy another shop's listing or photos.
- A wait for the creative choice, a listing idea, or interview answers is a normal pause.
- An unattended daily run continues only when a saved style range and, after the first day, a previous brief for this product key already exist. If none exists, stop and report that gap.

## Creative variation

- Follow [`creative-variation.md`](../creative-variation.md) on every day this workflow generates a video.
- The attention hook is one style factor. Also vary gender, appearance, clothing, environment, tone, and body language on a later day.
- Manual and automated runs use the same later-day rule.
- Reuse the same listing. Do not reuse the previous day's full style.

## Daily runs

- Each UTC day uses its own campaign key, so that day gets one new video and one new publication.
- Reuse the same listing and, unless the seller asks for a change, the same style range.
- Write a new creative brief for each new UTC day.
- Do not create a second listing for the same product key.
- Do not create a schedule unless the seller requests one.

## Approvals

- Ask before the listing write, the first paid video generation, and the first publication, unless a valid automation policy covers that action.
- Ask before paid listing-image generation only when the seller requested a generated image.
- A request to run this workflow does not by itself authorize spend or publication.
- After one requested video for that day is viewable, keep that video. Follow the generation skill's retry rule.

## Resume

Reuse a succeeded stage when its artifacts still exist and remain valid. Do not create a second listing, video, or publication for the same product key and UTC day.

## Completion

The day's run is complete only when the listing read-back succeeds and the publication skill confirms that day's social post. A scheduled post remains `waiting`.
