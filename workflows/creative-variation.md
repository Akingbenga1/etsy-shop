# Creative variation

Every workflow that generates a promotional video uses this rule. Skills stay unchanged. The workflow writes the day's brief, then the generation skill makes the video from that brief.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Subject, product facts, and a first creative source | One complete brief for that subject and UTC day | Saved `creative-brief.json` with hook type, opening line, presenter, setting, tone, and shot focus |
| A later UTC day for the same subject | A new brief whose style differs from the previous day's brief | Hook type and opening line change, and at least one of presenter, setting, tone, or shot focus also changes |
| The same UTC day and subject | The saved brief for that day is reused | No second brief and no second video for that day |
| A hook or style change that would invent product facts | Stop before video spend | Named gap; earlier artifacts kept |

## Style factors

Vary these factors together. The attention hook is one factor, and it is not the only factor.

- `hook_type` and `hook_line`: the opening attention hook
- `presenter`: who appears
- `setting`: the environment
- `tone`: the delivery
- `shot_focus`: what the video must show

Keep product name, product facts, and the call to action stable unless the seller changes them.

## Attention hooks

Use the catalog in [`contracts/attention-hooks.json`](../contracts/attention-hooks.json). The catalog follows the researched hook types: sneak peek, emotion trigger, FOMO, thought-provoking question, surprising fact, and problem solution.

- Put the hook in the first few seconds of the video.
- Write the opening line from real listing or seller facts.
- Skip a hook type when it cannot be written truthfully from those facts.
- Do not invent statistics, popularity counts, scarcity, or personal stories.

## First day

1. Collect or confirm the style range: allowed presenters, settings, tones, and shot focuses.
2. Choose one truthful hook type and write the opening line.
3. Fill every style factor.
4. Save `creative-brief.json` from [`creative-brief.template.json`](creative-brief.template.json).
5. Validate it:

```bash
python3 shared/validation.py creative-brief <creative-brief.json>
```

## Later day

1. Load the previous day's brief for the same subject.
2. Keep the saved style range unless the seller changes it.
3. Choose a different truthful hook type and a new opening line.
4. Change at least one of presenter, setting, tone, or shot focus, using values from the saved range when the range already contains another truthful option.
5. A slight change is enough. The product must stay recognizable.
6. Save the new day's `creative-brief.json`.
7. Validate the change before any video spend:

```bash
python3 shared/validation.py creative-brief <creative-brief.json> --previous <previous-creative-brief.json>
```

8. If the check fails, rewrite the brief. Do not generate from a repeated style.

## Manual and automated runs

- A manual run may show the proposed variation and wait for the seller to confirm or edit it.
- An automated run applies the next unused truthful hook type and the next unused style-range values. It does not wait for a new interview when a saved range already exists.
- If no truthful variation remains, stop and report that gap.
- After that day's first viewable video exists, keep that video. Follow the generation skill's retry rule.
