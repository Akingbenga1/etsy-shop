# Workflows

This directory holds named workflows. Each workflow combines existing skills in one declared sequence. Skills stay in `.cursor/skills/` and are not edited by a workflow.

## Contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| A workflow name plus that workflow's required inputs | The listed skills run in order, using their own contracts | Each stage artifact is saved on the run, and the workflow's completion check passes |
| A missing skill, credential, approval, or handoff | The run stops at that stage | A named gap, with earlier artifacts preserved |
| A repeated run with the same campaign key | Completed stages are reused | No duplicate listing, generation, or publication |
| A later UTC day that generates another promotional video for the same subject | The new brief changes style from the previous day | Hook type, gender, appearance, clothing, environment, tone, and body language differ, confirmed by the creative-brief check |

## Layout

```
workflows/
├── README.md
├── creative-variation.md
├── creative-brief.template.json
└── <workflow-name>/
    └── WORKFLOW.md
```

Add a new permutation by adding a new subdirectory. Do not change an existing skill to fit one workflow.

## Catalog

| Workflow | Sequence | Completion |
|----------|----------|------------|
| [`research-to-social-listing`](research-to-social-listing/WORKFLOW.md) | Research a product idea, create a listing, generate one promotional video, publish it | Listing read-back and confirmed social publication |
| [`listings-to-social`](listings-to-social/WORKFLOW.md) | Read existing shop listings, generate one promotional video for each, publish every video | Each selected listing has a confirmed social publication |
| [`ready-product-to-daily-social`](ready-product-to-daily-social/WORKFLOW.md) | List a finished product that is not yet in the shop, then make and publish one new promotional video each day | That day's listing read-back and confirmed social publication |

## Creative variation

Every workflow that generates a promotional video follows [`creative-variation.md`](creative-variation.md). A later day's video for the same subject changes the attention hook, gender, appearance, clothing, environment, tone, and body language, whether the run is manual or automated.

## Run rules

1. Read the chosen `WORKFLOW.md` and invoke only the skills it names.
2. Use **`shop-orchestration`** for the run ID, approvals, and duplicate prevention.
3. Pass validated handoffs between stages. Do not copy incidental tool output.
4. Complete the creative brief and, on a later day, the variation check before any video spend.
5. Interactive runs still need explicit approval for paid generation, listing writes, and publication.
6. An unattended run needs a user-approved time-limited policy and a schedule the user requested.
7. Finish only when the workflow's completion check passes.
