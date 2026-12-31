# Creative variation

Every workflow that generates a promotional video uses this rule. Skills stay unchanged. The workflow writes the brief, saves the generation prompt, and the next new video reads those saved records before choosing a new style.

## Capability contract

| Input | Guarantee | Observable outcome |
|-------|-----------|-------------------|
| Subject, product facts, and a first creative source | One complete brief and one saved generation record | Saved brief, prompt, style, and storyline for that subject |
| A new video for the same subject | The new style and storyline are chosen from a wider saved range and the previous saved prompt and brief | The new style changes complexion, wardrobe type, setting type, and delivery, and the new storyline is not the same as the previous saved storyline |
| Saved records from earlier workflow or skill runs | Those records are the only source of the previous style and storyline | The previous video file is not opened or watched |
| A retry of the same generation | The confirmed brief, style, and storyline for that generation are reused | The retry keeps the same style and storyline |
| An automated run after that subject already has a video for the current UTC day | The day's saved brief, video, and publication are reused | One automated video for that subject and day |
| A manual request for another video after one already exists | A new generation starts only when the user asks for it | The new video uses a different saved-style and storyline variation |
| A style or storyline change that would invent product facts, or a range with no unused value | Stop before video spend | Named gap; earlier artifacts kept |

## Style factors

Vary these factors together. The attention hook is one factor, and it is not the only factor.

- `hook_type` and `hook_line`: the opening attention hook
- `gender`: the presenter's gender
- `appearance`: the presenter's visible look
- `complexion`: the presenter's visible race or complexion class
- `clothing`: what the presenter wears
- `wardrobe_type`: the clothing category, such as casual, formal, or workwear
- `environment`: the place around the presenter
- `setting_type`: the setting category, such as indoor room, outdoor street, or studio
- `tone`: the spoken mood
- `delivery`: the delivery register, such as warm, direct, or curious
- `body_language`: how the presenter moves and holds the product
- `shot_focus`: what the video must show

Keep product name, product facts, and the call to action stable unless the seller changes them.

Gender needs at least two truthful options. Appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, and body language each need at least three truthful options in the saved style range. A new video must change complexion, wardrobe type, setting type, and delivery, not only the next unused nearby look. Write appearance and complexion as visible traits. Do not attach product claims, stereotypes, or invented personal stories to a presenter's gender, race, complexion, or clothing.

If the previous saved style has no complexion, wardrobe type, setting type, or delivery, still write the wider range and choose those new fields so the new look is visibly different from the saved appearance, clothing, environment, and tone. After that style is saved, later videos must change the saved distance fields.

## Storylines

Use the catalog in [`contracts/storylines.json`](../contracts/storylines.json). Keep every style factor. The storyline decides what happens after the hook.

The catalog includes demonstration discovery, mechanism loop, problem and solution, buyer question, observable details, before you buy, guided comparison, use occasion, staged reveal, personalization choice, myth or doubt, and gift occasion.

- Write a story range with every catalog storyline the product facts can support. A new brief needs at least six truthful storylines.
- Skip a storyline when it cannot be written truthfully from those facts.
- Choose the storyline at random. A new video must use a different storyline from the previous saved storyline.
- Write five beats for the chosen storyline: `setup`, `catchy_event`, `surprise`, `proof`, and `close`.
- Each beat must add a new event. The catchy event lands in the first seconds. The surprise is one mid-video turn. The proof shows the product paying off that turn. The close carries the call to action.
- Write every beat from real listing or seller facts. A generated presenter is a host or demonstrator.
- Do not invent a purchase, personal result, customer history, statistic, scarcity, or private story.
- If the previous saved record has no storyline, still write the story range and the five beats. After that story is saved, later videos must change the storyline and rewrite every beat.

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

That saved record is the style and story history for later generations. `period` records the UTC day. The previous style and storyline are the latest saved record for that subject.

## Choose the next style and storyline

1. If this is a retry of the same generation, reuse that generation's saved brief, style, and storyline. Confirm it with:

```bash
python3 shared/validation.py creative-brief <creative-brief.json> --retry-of <saved-creative-brief.json>
```

2. If the run is automated and this subject already has a video for the current UTC day, reuse that day's brief and video.
3. If the run is manual and a video already exists, start another video only when the user explicitly requests a new one.
4. Look up the previous saved style and storyline for the same subject:

```bash
python3 shared/creative_style.py previous --subject <subject-id>
```

5. Read only the saved brief and prompt. Do not open, watch, or re-describe the previous video to recover its style or storyline.
6. If no saved style exists, choose the first style from the confirmed range, choose one truthful storyline, write a truthful opening line, and write the five story beats.
7. If a saved style exists, write a new truthful opening line, then choose the next style and storyline at random from values that differ from that saved record. Do this for every new video, including a second video on the same UTC day:

```bash
python3 shared/creative_style.py next --subject <subject-id> --base <creative-brief.json> --hook-line <new-opening-line> --out <creative-brief.json>
```

8. The random choice changes the hook type, gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, body language, and storyline. Shot focus also changes when the range has another truthful option.
9. Write the five story beats for the chosen storyline from the product facts. Each beat must differ from the previous saved beat.
10. Confirm the new brief against the previous saved brief before any video spend:

```bash
python3 shared/validation.py creative-brief <creative-brief.json> --previous <previous-creative-brief.json>
```

11. Generate from the confirmed brief, then save the new prompt, style, and storyline.

## Generation handoff

- Pass the confirmed brief into generation. The prompt and character reference must match that brief's gender, appearance, complexion, clothing, wardrobe type, environment, setting type, tone, delivery, and body language.
- The generation prompt must follow the confirmed story beats in order. Each beat changes what the viewer sees or learns.
- When those presenter factors change, use a character reference that matches the new brief.
- Keep the product recognizable from the listing facts and product images.

## Manual and automated runs

- A manual run may show the randomly chosen variation and wait for the seller to confirm or edit it.
- A manual run may generate another new video only when the user explicitly requests that new video.
- An automated run uses the saved previous style and storyline and the random next choice. It does not wait for a new interview when a saved range already exists.
- An automated run keeps one video per subject and UTC day.
- A retry uses the same brief, style, and storyline as the generation it retries.
- If no truthful unused value remains, stop and report that gap.
- After a requested video is viewable, keep that video. Follow the generation skill's retry rule.
