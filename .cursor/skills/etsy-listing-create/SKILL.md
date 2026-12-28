---
name: etsy-listing-create
description: >-
  Create a shop listing from product details and images. Use when the user asks
  to add a product to their Etsy shop, create a listing, upload listing photos,
  or turn a generated or uploaded product image into a shop listing.
---

# Etsy Listing Create

Create one shop listing from product facts and images. Artifacts: [`etsy-shop/`](../../../etsy-shop/) — read [`etsy-shop/AGENTS.md`](../../../etsy-shop/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Product facts + uploaded or generated images + write-enabled shop connection | One recorded listing per product identity | Listing ID, URL, state, and image count confirmed by reading the listing back |
| Missing write permission | No silent failure | Named re-authorization step |
| Missing images or required listing facts | No listing created | Named gap |
| Image generation requested and appearance facts complete | One recorded still per image identity | Durable local image that matches the product facts |
| Image generation requested and appearance facts incomplete | No generation | Named missing image details |

## Image step

This skill owns the listing image. Use an uploaded image, generate one, or use both.

### Uploaded image

If the user supplies a local image, copy it into the run artifact directory and use it. Do not generate a replacement unless the user asks for one.

### Generated image

If no usable image exists, or the user asks to generate one, collect a complete image brief before any generation. Fill [`templates/listing-image-brief.template.json`](../../../etsy-shop/templates/listing-image-brief.template.json).

Required image facts:

- product name and product type
- appearance, including shape or style
- materials and colors
- personalization text when the product shows custom text
- what the photo must show
- setting and aspect ratio

If a research brief exists, use its product type, audience, and keywords only as context. Do not copy a competitor listing, competitor photos, or competitor branding into the image brief.

Write the generation prompt from the completed image brief. The prompt must describe the shop's own product and must not invent materials, colors, or personalization the user did not confirm. Save the brief and prompt in the run artifact directory.

Then generate the still with the connected image generator:

1. Check the quoted cost.
2. Prepare a durable generation operation with that cost.
3. Ask for explicit confirmation of the first interactive image spend in a run, then record approval.
4. Submit once, save the job ID, and wait until the image is viewable.
5. Save a durable local copy and confirm the file exists and shows the product.

The generated image must honestly show the product the buyer will receive. Uploaded images still work when image generation is unavailable.

Do not use another shop's listing photos as this shop's product images.

## Workflow

Use the supplied run ID or create a run as described in **`shop-orchestration`**.

1. Confirm the shop connection with **`etsy-store-connect`**.
2. If the current grant cannot write listings, start authorization again so the user can approve listing write access.
3. Collect title, description, price, quantity, category, who made it, when it was made, and whether the listing should stay a draft or go live.
4. If a research brief exists, use its audience and keywords to help write the listing. Do not copy a competitor listing as this shop's product.
5. Complete the image step. Use an uploaded image, or collect the image brief, write the prompt, generate the still, and save a durable copy.
6. For a physical listing that should go live, list the shop shipping and processing profiles and use an existing profile. Do not invent profile IDs.

```bash
python3 etsy-shop/scripts/create_listing.py profiles
```

7. Write the request file from [`templates/listing-request.template.json`](../../../etsy-shop/templates/listing-request.template.json).
8. Prepare a durable listing operation:

```bash
python3 shared/workflow.py prepare --run <run-id> --kind listing --identity <listing-identity.json> --content <listing-request.json>
```

Identity:

```json
{"shop_id": "<shop id>", "title": "<listing title>", "image_sha256": ["<sha256>"]}
```

9. Ask for explicit confirmation of the first interactive listing in a run, then record approval:

```bash
python3 shared/workflow.py approve --operation <operation-id> --content <listing-request.json> --user-confirmed
```

After that approval, updated listing content and confirmed retries continue automatically. Unattended runs do not need a separate policy approval.

10. Create and verify the listing:

```bash
python3 etsy-shop/scripts/create_listing.py create --run <run-id> --operation <operation-id> --request <listing-request.json>
```

The helper records submission intent, creates the listing, uploads the images, optionally activates the listing, then reads the listing back. Success requires a listing ID, the expected image count, and a saved handoff that validates against [`contracts/shop-listing.schema.json`](../../../contracts/shop-listing.schema.json).

11. Mark the listing stage succeeded only after that verification.

```bash
python3 shared/workflow.py stage --run <run-id> --stage listing --status succeeded --artifact <listing.json>
```

Default to a draft unless the user asks to publish the listing live. A later video or post should use this shop listing, not a competitor example.

## Checklist

1. Confirm shop credentials without printing them.
2. Confirm listing write access, or re-authorize.
3. Collect product facts.
4. Complete the image step: upload a photo, or gather appearance facts, write the prompt, and generate the still.
5. Create at most one listing for the same identity.
6. Read the listing back and confirm the images are present.
7. Pass the verified shop listing to later video or publishing steps.
