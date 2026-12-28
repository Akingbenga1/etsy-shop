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

## Image sources

Accept either source, or both:

- A local image the user uploaded or supplied.
- A still image generated for this product.

If no image exists and the user asks to generate one, use the connected image generator after a cost check and the first interactive spend approval. Save a durable local copy before creating the listing. The image must honestly show the product the buyer will receive. Uploaded images still work when image generation is unavailable.

Do not use another shop's listing photos as this shop's product images.

## Workflow

Use the supplied run ID or create a run as described in **`shop-orchestration`**.

1. Confirm the shop connection with **`etsy-store-connect`**.
2. If the current grant cannot write listings, start authorization again so the user can approve listing write access.
3. Collect title, description, price, quantity, category, who made it, when it was made, and whether the listing should stay a draft or go live.
4. If a research brief exists, use its audience and keywords to help write the listing. Do not copy a competitor listing as this shop's product.
5. Resolve images. Copy each image into the run artifact directory.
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
3. Collect product facts and images from an upload or a generated still.
4. Create at most one listing for the same identity.
5. Read the listing back and confirm the images are present.
6. Pass the verified shop listing to later video or publishing steps.
