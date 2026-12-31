# Workflows

This directory holds named workflows. Each workflow combines existing skills in one declared sequence. Skills stay in `.cursor/skills/` and are not edited by a workflow.

## Contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| A workflow name plus that workflow's required inputs | The listed skills run in order, using their own contracts | Each stage artifact is saved on the run, and the workflow's completion check passes |
| A missing skill, credential, approval, or handoff | The run stops at that stage | A named gap, with earlier artifacts preserved |
| A repeated run with the same campaign key | Completed stages are reused | No duplicate listing, generation, or publication |
| A new promotional video for the same subject | The new brief is chosen from a wider saved range and the previous saved prompt, style, and storyline | The new style changes complexion, wardrobe type, setting type, and delivery, the new storyline differs from the previous saved storyline, and the previous video is not opened |
| A retry of the same generation | The confirmed brief, style, and storyline for that generation are reused | The retry keeps the same style and storyline |
| An automated run after that subject already has a video for the current UTC day | The day's video is reused | One automated video for that subject and day |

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

Every workflow that generates a promotional video follows [`creative-variation.md`](creative-variation.md). Each run saves its brief, prompt, style, and storyline, then the next video for that subject reads those saved records and chooses a different random style and storyline from a wider range.

## Run rules

1. Read the chosen `WORKFLOW.md` and invoke only the skills it names.
2. Use **`shop-orchestration`** for the run ID, approvals, and duplicate prevention.
3. Pass validated handoffs between stages. Do not copy incidental tool output.
4. Save each generation's brief and prompt. Before a new video, read that saved style and storyline and choose a different random style and storyline before any video spend. A retry reuses the same style and storyline. An automated run keeps one video per subject and UTC day.
5. Interactive runs still need explicit approval for paid generation, listing writes, and publication.
6. An unattended run needs a user-approved time-limited policy and a schedule the user requested.
7. Finish only when the workflow's completion check passes.
