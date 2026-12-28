# AGENTS.md — UGC generator adapter (Higgsfield)

Adapter for generating user-generated-content style ad videos via Higgsfield MCP.

## Layout

```
ugc-higgsfield/
├── AGENTS.md
├── config/
│   └── ugc-brief.example.json
├── reference/
│   ├── workflow-catalog.md
│   └── model-selection.md
├── templates/
│   ├── ugc-brief.template.json
│   └── generation-manifest.template.json
└── output/
    └── .gitkeep
```

## Agent skill

Invoke **`ugc-higgsfield-generate`** to create UGC-style videos from a product brief.

## Credentials

Higgsfield account and credits are managed by the Higgsfield MCP integration — no local OAuth files. Confirm billing with `balance` or `show_plans_and_credits` before expensive runs.

## Output

Generated videos are returned by Higgsfield tools. A generation is complete only when its job succeeded and the resulting video is viewable.

Record each generation through **`shop-orchestration`** before submitting it. Copy [`templates/generation-manifest.template.json`](templates/generation-manifest.template.json) to the `media.json` path returned by `python3 shared/workflow.py artifact --run <run-id> --name media.json`.

Fill the manifest and run `python3 shared/validation.py publishable-media <media.json> --prepare-media`. It must satisfy [`../contracts/publishable-media.schema.json`](../contracts/publishable-media.schema.json) before handoff.

The publisher consumes the manifest without depending on Higgsfield-specific prompt or job state.

## Defaults

- Aspect ratio **9:16** for TikTok/Reels/Shorts
- Confirm credit cost with `get_cost: true` before generating; require user approval for the first interactive generation. Content updates, confirmed retries, and unattended runs continue automatically.
- After one UGC video is viewable, use that first video. A retry requires a detailed explanation of why and explicit human approval. Automated runs allow no retry and hand the first video to publication immediately.
- Start manifests as `pending`; mark them `ready` only after verifying the video
