# Creative variation

Every workflow that generates a promotional video uses this rule. Skills stay unchanged. The workflow writes the brief, saves the generation prompt, and the next run reads those saved records before choosing a new style.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Subject, product facts, and a first creative source | One complete brief and one saved generation record | Saved brief, prompt, and style for that subject |
| A later generated video for the same subject | The new style is chosen from the previous saved prompt and brief | The new style is not the same as the previous saved style |
| Saved records from earlier workflow or skill runs | Those records are the only source of the previous style | The previous video file is not opened or watched |
| The same UTC day and subject after a video already exists | The saved brief and prompt for that day are reused | No second video for that day |
| A style change that would invent product facts, or a range with no unused value | Stop before video spend | Named gap; earlier artifacts kept |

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

## Save every generation

After every workflow or skill run that prepares a promotional video, save the brief and the exact generation prompt:

```bash
python3 shared/creative_style.py save --run <run-id> --brief <creative-brief.json> --prompt <prompt-file>
```

That saved record is the style history for later runs.

## Choose the next style

1. Look up the previous saved style for the same subject:

```bash
python3 shared/creative_style.py previous --subject <subject-id>
```

2. Read only the saved brief and prompt. Do not open, watch, or re-describe the previous video to recover its style.
3. If no saved style exists, choose the first style from the confirmed range and write a truthful opening line.
4. If a saved style exists, write a new truthful opening line, then choose the next style at random from values that differ from that saved style:

```bash
python3 shared/creative_style.py next --subject <subject-id> --base <creative-brief.json> --hook-line <new-opening-line> --out <creative-brief.json>
```

5. The random choice changes the hook type, gender, appearance, clothing, environment, tone, and body language. Shot focus also changes when the range has another truthful option.
6. Confirm the new brief against the previous saved brief before any video spend:

```bash
python3 shared/validation.py creative-brief <creative-brief.json> --previous <previous-creative-brief.json>
```

7. Generate from the confirmed brief, then save the new prompt and style.

## Generation handoff

- Pass the confirmed brief into generation. The prompt and character reference must match that brief's gender, appearance, clothing, environment, tone, and body language.
- When those presenter factors change, use a character reference that matches the new brief.
- Keep the product recognizable from the listing facts and product images.

## Manual and automated runs

- A manual run may show the randomly chosen variation and wait for the seller to confirm or edit it.
- An automated run uses the saved previous style and the random next-style choice. It does not wait for a new interview when a saved range already exists.
- If no truthful unused value remains, stop and report that gap.
- After that day's first viewable video exists, keep that video. Follow the generation skill's retry rule.
