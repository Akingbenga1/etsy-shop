# Higgsfield workflow catalog

Namespace: `plugin-higgsfield-higgsfield`

Always call `get_workflow_instructions` (no args) first to list current workflows, then call with `{ "workflow": "<name>" }` to load steps. Workflow names evolve, so never assume `ugc` exists without checking the returned catalog.

## Common UGC / ad workflows

| Trigger intent | Workflow name (load via get_workflow_instructions) |
|----------------|--------------------------------------------------|
| UGC talking-head / product ad | Best UGC workflow returned by the live catalog |
| Product marketing video | Marketing Studio via `show_marketing_studio` |
| Multiply one ad into variants | `ad-multiplier` |
| Character consistency | `character-sheet` (before generation) |

## Standard generation flow

1. `get_workflow_instructions` → load matching workflow
2. `media_upload_widget` or `media_import_url` → product image `media_id`
3. `models_explore` action `recommend` if model unclear
4. `generate_video` with `aspect_ratio: "9:16"`, appropriate model
5. Use the status/display tools prescribed by the loaded workflow
6. Confirm the video is viewable and capture `media_id`, asset URL/path, and job identifiers
7. Write a manifest from `templates/generation-manifest.template.json`

## UGC preset hooks

For UGC/Tutorial/Unboxing/Product Review presets: list hooks/settings first if IDs missing (per `generate_video` tool docs).

## Handoff to TikTok

Save a pending manifest and run `python3 shared/validation.py publishable-media <file> --prepare-media`, then invoke **`tiktok-ads-upload`** with the same run ID. The publisher uploads or imports the actual asset; Higgsfield media IDs are not passed to the publisher.
