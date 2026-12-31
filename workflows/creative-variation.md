# Creative variation

Every workflow that generates a promotional video uses this rule. Skills stay unchanged. The workflow writes the day's brief, then the generation skill makes the video from that brief.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Subject, product facts, and a first creative source | One complete brief for that subject and UTC day | Saved `creative-brief.json` with hook, gender, appearance, clothing, environment, tone, body language, and shot focus |
| A later UTC day for the same subject | A new brief whose style differs from the previous day's brief | Hook type and opening line change, and gender, appearance, clothing, environment, tone, and body language also change |
| The same UTC day and subject | The saved brief for that day is reused | No second brief and no second video for that day |
| A hook or style change that would invent product facts | Stop before video spend | Named gap; earlier artifacts kept |
| A style range that cannot supply a later-day change | Stop before video spend | Named gap until the seller expands the range |

## Style factors

Vary these factors together. The attention hook is one factor, and it is not the only factor.

- `hook_type` and `hook_line`: the opening attention hook
- `gender`: the presenter's gender
- `appearance`: the presenter's visible race and look
- `clothing`: what the presenter wears
- `environment`: the place around the presenter
- `tone`: the delivery
- `body_language`: how the presenter moves and holds the product
- `shot_focus`: what the video must show

Keep product name, product facts, and the call to action stable unless the seller changes them.

Each varied factor needs at least two truthful options in the saved style range. Write appearance as a visible look. Do not attach product claims, stereotypes, or invented personal stories to a presenter's gender, race, or clothing.

## Attention hooks

Use the catalog in [`contracts/attention-hooks.json`](../contracts/attention-hooks.json). The catalog follows the researched hook types: sneak peek, emotion trigger, FOMO, thought-provoking question, surprising fact, and problem solution.

- Put the hook in the first few seconds of the video.
- Write the opening line from real listing or seller facts.
- Skip a hook type when it cannot be written truthfully from those facts.
- Do not invent statistics, popularity counts, scarcity, or personal stories.

## First day

1. Collect or confirm the style range: allowed genders, appearances, clothing, environments, tones, body languages, and shot focuses.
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
4. Change gender, appearance, clothing, environment, tone, and body language, using unused values from the saved range.
5. Shot focus may stay the same when the product still needs the same view. Change it when the range has another truthful option and the previous focus would repeat the same demonstration.
6. Save the new day's `creative-brief.json`.
7. Validate the change before any video spend:

```bash
python3 shared/validation.py creative-brief <creative-brief.json> --previous <previous-creative-brief.json>
```

8. If the check fails, rewrite the brief. Do not generate from a repeated style.

## Generation handoff

- Pass the confirmed brief into generation. The prompt and character reference must match that day's gender, appearance, clothing, environment, tone, and body language.
- When those presenter factors change, use a character reference that matches the new brief.
- Keep the product recognizable from the listing facts and product images.

## Manual and automated runs

- A manual run may show the proposed variation and wait for the seller to confirm or edit it.
- An automated run applies the next unused truthful hook type and the next unused style-range values. It does not wait for a new interview when a saved range already exists.
- If no truthful variation remains, stop and report that gap.
- After that day's first viewable video exists, keep that video. Follow the generation skill's retry rule.
