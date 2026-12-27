# Model selection guide

Call `models_explore` with `action: "recommend"` when unsure.

| Need | Default model hint | Notes |
|------|-------------------|-------|
| General text-to-video UGC | `seedance_2_5` | Reference consistency |
| Multi-shot + audio | `kling3_0` | Motion / audio |
| 2K keyframes + refs | `minimax_h3` | Image/video/audio refs |
| Preset-driven UGC | `higgsfield_preset` + `preset_id` from `presets_show` | Hooks/settings for UGC presets |
| Ads / product | `marketing_studio_video` | Via Marketing Studio flow |

## Params

- `aspect_ratio: "9:16"` — TikTok vertical (explicit; Marketing Studio defaults 16:9)
- `duration` — match platform (15–30s common for ads)
- `get_cost: true` — preflight credits before user-approved generation
- `use_unlim: true` — only when user explicitly opts into unlimited/trial balance

## Media roles

Pass `medias[].value` as `media_id` from upload/import — never raw HTTPS URLs.

Inspect selected model's `medias[].roles` via `models_explore`.
