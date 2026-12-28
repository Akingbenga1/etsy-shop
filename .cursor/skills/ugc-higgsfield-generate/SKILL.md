---
name: ugc-higgsfield-generate
description: >-
  Generate UGC-style marketing videos for Etsy products using Higgsfield MCP.
  Use when the user asks to create UGC, AI video ads, product demo videos,
  talking-head ads, or Higgsfield video generation. Artifacts in ugc-higgsfield/.
---

# UGC Generator (Higgsfield)

Create UGC-style ad videos via Higgsfield MCP. Artifacts: [`ugc-higgsfield/`](../../../ugc-higgsfield/) — read [`ugc-higgsfield/AGENTS.md`](../../../ugc-higgsfield/AGENTS.md).

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Product brief + optional product image | One recorded Higgsfield job per requested generation | Viewable video + ready media manifest |
| A UGC video has already been generated and is viewable | The first completed video is the deliverable | No retry unless a human approves after a detailed explanation of why. Automated runs never retry and hand that video to publication immediately. |
| Missing brief fields | Clarified brief | Completed brief before generation |
| User has not approved spend | Cost shown first | `get_cost: true` result before submit |

## Access method

Run `GetDynamicTools` pattern `higgsfield|generate_video|get_workflow_instructions` at start. If the required tools are unavailable, stop and ask the user to enable/authenticate the Higgsfield MCP in Cursor; do not replace it with an unrelated generator.

## Workflow

### 1. Brief

Use the supplied run ID or create a run as described in **`shop-orchestration`**.

If a research handoff exists, validate it:

```bash
python3 shared/validation.py research-brief <research-brief.json>
```

Require `status: "ready"` and a filled `subject`. If the brief is still `discovery`, stop and wait for the user to choose a product. If a verified shop listing exists, use that listing as the media `subject`. Otherwise copy the ready research `subject` only when it is the user's own product. Do not promote a competitor listing. Use the brief's audience, keywords, and selected recommendation to write the creative brief.

Fill from user input using [`config/ugc-brief.example.json`](../../../ugc-higgsfield/config/ugc-brief.example.json):
- product_name, hook, target_audience, call_to_action, aspect_ratio (default **9:16**)
- `subject`: stable product `id`, `name`, and `url`, plus `collection_url` for the shop when available

### 2. Load workflow

```
get_workflow_instructions            → live catalog
get_workflow_instructions {workflow} → load the matching UGC/ad workflow
```

Catalog: [`reference/workflow-catalog.md`](../../../ugc-higgsfield/reference/workflow-catalog.md).

If workflow bundles a template file, use `get_workflow_bundle_file`.

### 3. Product media

- Local image: `media_upload_widget` (Apps UI) or `media_upload` + PUT + `media_confirm`
- URL: `media_import_url` → `media_id`

### 4. Model + cost

`models_explore` recommend if needed — see [`reference/model-selection.md`](../../../ugc-higgsfield/reference/model-selection.md).

Preflight: `generate_video` with `get_cost: true`.

### 5. Generate once

Create identity and content files in the run directory:

```json
{"campaign": "<stable campaign key or run ID>", "subject_id": "<subject.id>", "variant": "default"}
```

The content file contains the complete brief, prompt, model, duration, aspect ratio, and source media identifiers.

```bash
python3 shared/workflow.py prepare --run <run-id> --kind generation --identity <generation-identity.json> --content <generation-content.json> --cost <quoted-cost> --unit credits
```

Follow the existing operation's recovery state in **`shop-orchestration`**. If a job already exists, resume polling it. If the previous submission is uncertain, inspect Higgsfield's job history for the matching request; do not generate another video until the outcome is known.

Confirm with the user before the first credit spend in an interactive run. After that approval, content updates and confirmed retries continue automatically. Unattended runs do not need a separate policy approval. Record approval when it is still required, then call:

```bash
python3 shared/workflow.py begin --operation <operation-id> --content <generation-content.json>
```

Only after `submit_once`, call:

```
generate_video {
  model, prompt, aspect_ratio: "9:16", duration,
  medias: [{ value: media_id, role: ... }]
}
```

Immediately save the returned job ID using `python3 shared/workflow.py update --operation <operation-id> --status submitted --data <result.json>`.

Follow the loaded workflow's status/display instructions. Poll with bounded waits; if the job is still running, mark the stage `waiting` and resume later. If submission times out, mark the operation `unknown`. Mark it `failed` only when Higgsfield confirms that no job was created.

When one UGC video has been generated and is viewable, use that first video. Do not start another generation, quality retry, or replacement clip for visual defects, continuity issues, or preference.

A retry after that first video is forbidden unless both of these happen, in order:
1. Give a detailed explanation of why the existing video cannot be used.
2. A human explicitly approves that retry after reading the explanation.

An earlier request to generate the video is not approval for a retry. Record the human approval before any replacement submission.

When the run is automated or unattended, no retry is allowed at all. Use the first generated video and hand it immediately to publication.

Inspection still confirms the file is viewable and matches the media contract before handoff. A failed job that produced no viewable video is not this case; recover that operation under **`shop-orchestration`** before any new submission.

### 6. Save validated handoff

Get the manifest path:

```bash
python3 shared/workflow.py artifact --run <run-id> --name media.json
```

Copy [`templates/generation-manifest.template.json`](../../../ugc-higgsfield/templates/generation-manifest.template.json) to that path. Fill `run_id`, `source`, `asset`, `subject`, and `creative`. Set `source.ai_generated` to `true`. Omit optional fields that have no value. Leave verification as `pending`.

```bash
python3 shared/validation.py publishable-media <media.json> --prepare-media
```

This checks the contract, downloads or reads the video, inspects its actual media type, aspect ratio, and duration, saves a durable copy, and records its SHA-256 checksum. View the completed clip to confirm it is viewable. Do not regenerate it to chase a preferred look. After the first viewable video exists, a replacement requires the explanation and human approval above, and an automated run must keep that first video.

```bash
python3 shared/workflow.py update --operation <operation-id> --status succeeded --data <result.json>
python3 shared/workflow.py stage --run <run-id> --stage generation --status succeeded --artifact <media.json>
```

Include the manifest path in the operation result. The manifest must satisfy [`contracts/publishable-media.schema.json`](../../../contracts/publishable-media.schema.json).

### 7. Optional handoff

If called by an orchestrating skill, return the manifest to that skill. Otherwise offer **`ugc-to-tiktok-pipeline`** or **`tiktok-ads-upload`**.

## Checklist

1. Confirm Higgsfield MCP available.
2. Complete brief — do not guess product details.
3. Load workflow instructions before multi-step video builds.
4. Preflight cost and record the first interactive approval when it is still required.
5. Record the operation before submission and save the job ID immediately afterward.
6. Verify generation is viewable before reporting success.
7. After one UGC video exists, use it. Allow a retry only after a detailed explanation and explicit human approval. In an automated run, allow no retry and hand the first video to publication immediately.
8. Save a complete ready manifest for downstream publication.
