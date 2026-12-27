---
name: ugc-higgsfield-generate
description: >-
  Generate UGC-style marketing videos for Etsy products using Higgsfield MCP.
  Use when the user asks to create UGC, AI video ads, product demo videos,
  talking-head ads, or Higgsfield video generation. Artifacts in ugc-higgsfield/.
---

# UGC Generator (Higgsfield)

Create UGC-style ad videos via Higgsfield MCP. Artifacts: [`ugc-higgsfield/`](../../ugc-higgsfield/) — read [`ugc-higgsfield/AGENTS.md`](../../ugc-higgsfield/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Product brief + optional product image | Higgsfield job completes | Viewable video + ready media manifest |
| Missing brief fields | Clarified brief | Completed `ugc-brief.local.json` before generation |
| User has not approved spend | Cost shown first | `get_cost: true` result before submit |

## Access method

Run `GetDynamicTools` pattern `higgsfield|generate_video|get_workflow_instructions` at start. If the required tools are unavailable, stop and ask the user to enable/authenticate the Higgsfield MCP in Cursor; do not replace it with an unrelated generator.

## Workflow

### 1. Brief

Fill from user input using [`config/ugc-brief.example.json`](../../ugc-higgsfield/config/ugc-brief.example.json):
- product_name, hook, target_audience, call_to_action, aspect_ratio (default **9:16**)

### 2. Load workflow

```
get_workflow_instructions            → live catalog
get_workflow_instructions {workflow} → load the matching UGC/ad workflow
```

Catalog: [`reference/workflow-catalog.md`](../../ugc-higgsfield/reference/workflow-catalog.md).

If workflow bundles a template file, use `get_workflow_bundle_file`.

### 3. Product media

- Local image: `media_upload_widget` (Apps UI) or `media_upload` + PUT + `media_confirm`
- URL: `media_import_url` → `media_id`

### 4. Model + cost

`models_explore` recommend if needed — see [`reference/model-selection.md`](../../ugc-higgsfield/reference/model-selection.md).

Preflight: `generate_video` with `get_cost: true`. Confirm with user before spending credits.

### 5. Generate

```
generate_video {
  model, prompt, aspect_ratio: "9:16", duration,
  medias: [{ value: media_id, role: ... }]
}
```

Follow the loaded workflow's status/display instructions. Do not assume tool names or declare success from submission alone.

Verify that the returned video is viewable and suitable for publishing (video media type, intended 9:16 ratio, expected duration).

### 6. Save validated handoff

Copy [`templates/generation-manifest.template.json`](../../ugc-higgsfield/templates/generation-manifest.template.json) to `ugc-higgsfield/output/{date}-{slug}-manifest.json`.

Fill `source.media_id`, job/generation identifiers, asset URL or local path, creative metadata, and `verification.checked_at`. Keep `verification.status` as `ready` only after the video is viewable.

The manifest must satisfy [`contracts/publishable-media.schema.json`](../../contracts/publishable-media.schema.json). This contract allows another publishing adapter to consume the asset without understanding Higgsfield internals.

### 7. Optional handoff

Offer **`ugc-to-tiktok-pipeline`** for coordinated publication or **`tiktok-ads-upload`** for publishing only.

## Checklist

1. Confirm Higgsfield MCP available.
2. Complete brief — do not guess product details.
3. Load workflow instructions before multi-step video builds.
4. Preflight cost unless user pre-approved unlimited/credits.
5. Verify generation is viewable before reporting success.
6. Save a complete ready manifest for downstream publication.
