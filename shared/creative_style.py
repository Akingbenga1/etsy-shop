#!/usr/bin/env python3
"""Save and vary promotional video style from recorded prompt information."""

from __future__ import annotations

import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if sys.path[:1] and Path(sys.path[0] or ".").resolve() == _SCRIPT_DIR:
    sys.path.pop(0)
_REPO = str(_SCRIPT_DIR.parent)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

import argparse
import json
import secrets
from typing import Any

from shared.storage import now, read_json, safe_id, state_root, write_json
from shared.validation import (
    DISTANCE_STYLE_FACTORS,
    LATER_STYLE_FACTORS,
    STORY_BEATS,
    STYLE_RANGE_FIELDS,
    attention_hook_ids,
    check_creative_brief,
    storyline_ids,
    validate_contract,
)

STYLE_FIELDS = (
    "hook_type",
    "hook_line",
    "gender",
    "appearance",
    "clothing",
    "environment",
    "tone",
    "body_language",
    "shot_focus",
)


def artifact_dir(run_id: str) -> Path:
    return state_root() / "runs" / safe_id(run_id) / "artifacts"


def style_from_mapping(value: Any) -> dict | None:
    if not isinstance(value, dict):
        return None
    if all(isinstance(value.get(field), str) and value[field].strip() for field in STYLE_FIELDS):
        style = {field: value[field] for field in STYLE_FIELDS}
        for field in DISTANCE_STYLE_FACTORS:
            if isinstance(value.get(field), str) and value[field].strip():
                style[field] = value[field]
        return style
    return None


def story_from_mapping(value: Any) -> dict | None:
    if not isinstance(value, dict):
        return None
    fields = ("storyline_type",) + STORY_BEATS
    if all(isinstance(value.get(field), str) and value[field].strip() for field in fields):
        return {field: value[field] for field in fields}
    return None


def record_from_payload(payload: Any, path: Path) -> dict | None:
    if not isinstance(payload, dict):
        return None
    subject_id = payload.get("subject_id")
    period = payload.get("period")
    style = style_from_mapping(payload.get("style"))
    prompt = payload.get("prompt") if isinstance(payload.get("prompt"), str) else ""
    style_range = payload.get("style_range") if isinstance(payload.get("style_range"), dict) else None
    story = story_from_mapping(payload.get("story"))
    story_range = payload.get("story_range") if isinstance(payload.get("story_range"), dict) else None

    brief = payload.get("brief")
    if isinstance(brief, dict):
        nested = brief.get("creative_brief") if isinstance(brief.get("creative_brief"), dict) else brief
        subject_id = subject_id or nested.get("subject_id") or brief.get("subject", {}).get("id")
        period = period or nested.get("period")
        style = style or style_from_mapping(nested.get("style"))
        style_range = style_range or nested.get("style_range")
        story = story or story_from_mapping(nested.get("story"))
        story_range = story_range or nested.get("story_range")
        prompt = prompt or (brief.get("prompt") if isinstance(brief.get("prompt"), str) else "")

    creative = payload.get("creative")
    if isinstance(creative, dict) and not prompt:
        prompt = creative.get("prompt") if isinstance(creative.get("prompt"), str) else ""
        subject = payload.get("subject")
        if isinstance(subject, dict):
            subject_id = subject_id or subject.get("id")

    if not subject_id or not style:
        return None
    return {
        "path": str(path),
        "subject_id": str(subject_id),
        "period": str(period or ""),
        "style": style,
        "style_range": style_range,
        "story": story,
        "story_range": story_range,
        "prompt": prompt,
        "saved_at": payload.get("saved_at") or "",
        "run_id": payload.get("run_id") or "",
        "mtime": path.stat().st_mtime,
    }


def saved_records(subject_id: str) -> list[dict]:
    records = []
    runs = state_root() / "runs"
    if not runs.is_dir():
        return records
    for path in sorted(runs.glob("*/artifacts/*.json")):
        try:
            payload = read_json(path)
        except (OSError, ValueError, json.JSONDecodeError):
            continue
        record = record_from_payload(payload, path)
        if record and record["subject_id"] == subject_id:
            records.append(record)
    records.sort(key=lambda item: (item["saved_at"], item["mtime"], item["period"]))
    return records


def previous_style(subject_id: str) -> dict | None:
    records = saved_records(subject_id)
    return records[-1] if records else None


def choose_different(options: list[str], previous: str | None) -> str:
    choices = [item for item in options if item != previous] if previous else list(options)
    if not choices:
        raise ValueError("No unused style value remains for a required factor.")
    return secrets.choice(choices)


def merged_story_range(previous: dict | None, base: dict) -> dict:
    current = base.get("story_range") if isinstance(base.get("story_range"), dict) else {}
    saved = previous.get("story_range") if previous and isinstance(previous.get("story_range"), dict) else {}
    options = []
    for item in list(saved.get("storyline_types") or []) + list(current.get("storyline_types") or []):
        if item not in options:
            options.append(item)
    previous_story = previous.get("story") if previous and isinstance(previous.get("story"), dict) else None
    if previous_story and previous_story.get("storyline_type") and previous_story["storyline_type"] not in options:
        options.append(previous_story["storyline_type"])
    return {"storyline_types": options}


def merged_range(previous: dict, base: dict) -> dict:
    current = base.get("style_range") if isinstance(base.get("style_range"), dict) else {}
    saved = previous.get("style_range") if isinstance(previous.get("style_range"), dict) else {}
    merged = {}
    for key, values in {**current, **saved}.items():
        options = []
        for item in list(saved.get(key) or []) + list(current.get(key) or []):
            if item not in options:
                options.append(item)
        merged[key] = options
    for field, value in previous["style"].items():
        range_field = STYLE_RANGE_FIELDS.get(field)
        if range_field:
            merged.setdefault(range_field, [])
            if value not in merged[range_field]:
                merged[range_field].append(value)
    return merged


def apply_story(brief: dict, story: dict | None, previous: dict | None) -> None:
    brief["story_range"] = merged_story_range(previous, brief)
    if not brief["story_range"]["storyline_types"]:
        brief["story_range"]["storyline_types"] = sorted(storyline_ids())
    previous_story = previous.get("story") if previous and isinstance(previous.get("story"), dict) else None
    chosen = brief.get("story") if isinstance(brief.get("story"), dict) else {}
    if story:
        chosen = {**chosen, **story}
    chosen["storyline_type"] = choose_different(
        brief["story_range"]["storyline_types"],
        previous_story.get("storyline_type") if previous_story else None,
    )
    brief["story"] = chosen
    if previous_story:
        repeated = [
            field for field in STORY_BEATS
            if isinstance(chosen.get(field), str) and chosen.get(field) == previous_story.get(field)
        ]
        if repeated:
            raise ValueError("The new story beats must differ from the previous saved story.")


def next_brief(base: dict, hook_line: str, previous: dict | None, story: dict | None = None) -> dict:
    if story is None and not story_from_mapping(base.get("story")):
        raise ValueError("The next brief needs new story beats.")
    brief = json.loads(json.dumps(base))
    brief["contract_version"] = "1.3"
    if previous:
        brief["style_range"] = merged_range(previous, brief)
    previous_style = previous["style"] if previous else None
    hook_ids = sorted(attention_hook_ids())
    brief["style"]["hook_type"] = choose_different(
        hook_ids, previous_style["hook_type"] if previous_style else None
    )
    if previous_style and hook_line == previous_style["hook_line"]:
        raise ValueError("The new opening line must differ from the previous saved opening line.")
    brief["style"]["hook_line"] = hook_line
    for field in LATER_STYLE_FACTORS + DISTANCE_STYLE_FACTORS:
        range_field = STYLE_RANGE_FIELDS[field]
        if range_field not in brief.get("style_range", {}):
            raise ValueError(f"style_range.{range_field} is required for the next style.")
        brief["style"][field] = choose_different(
            brief["style_range"][range_field],
            previous_style.get(field) if previous_style else None,
        )
    shot_options = brief["style_range"]["shot_focuses"]
    brief["style"]["shot_focus"] = choose_different(
        shot_options,
        previous_style["shot_focus"] if previous_style and len(shot_options) > 1 else None,
    )
    apply_story(brief, story, previous)
    check_creative_brief(brief, previous_brief(previous, brief) if previous else None)
    return brief


def previous_brief(previous: dict, base: dict) -> dict:
    style = previous["style"]
    has_distance = all(field in style for field in DISTANCE_STYLE_FACTORS)
    saved_range = previous.get("style_range") if isinstance(previous.get("style_range"), dict) else None
    story = story_from_mapping(previous.get("story"))
    brief = {
        "contract_version": "1.3" if story else ("1.2" if has_distance else "1.1"),
        "run_id": previous.get("run_id") or "previous",
        "subject_id": previous["subject_id"],
        "period": previous["period"] or "1970-01-01",
        "creative_source": "prior_brief",
        "product_name": base.get("product_name") or "previous",
        "call_to_action": base.get("call_to_action") or "previous",
        "duration_seconds": base.get("duration_seconds") or 15,
        "style": style,
        "style_range": merged_range(previous, base) if has_distance or story else (saved_range or merged_range(previous, base)),
    }
    if story:
        brief["story"] = story
        brief["story_range"] = merged_story_range(previous, base)
        if len(brief["story_range"]["storyline_types"]) < 6:
            brief["story_range"]["storyline_types"] = sorted(storyline_ids())
    return brief


def save_style(run_id: str, brief: dict, prompt: str) -> Path:
    check_creative_brief(brief)
    if not prompt.strip():
        raise ValueError("Generation style requires the saved prompt.")
    record = {
        "contract_version": "1.0",
        "run_id": run_id,
        "subject_id": brief["subject_id"],
        "period": brief["period"],
        "style": brief["style"],
        "style_range": brief["style_range"],
        "prompt": prompt,
        "saved_at": now(),
    }
    story = story_from_mapping(brief.get("story"))
    if story:
        record["story"] = story
        record["story_range"] = brief.get("story_range") or {"storyline_types": [story["storyline_type"]]}
    validate_contract("generation-style", record)
    directory = artifact_dir(run_id)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"generation-style-{safe_id(brief['subject_id'])}-{safe_id(run_id)}.json"
    write_json(path, record)
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    previous = sub.add_parser("previous")
    previous.add_argument("--subject", required=True)
    nxt = sub.add_parser("next")
    nxt.add_argument("--subject", required=True)
    nxt.add_argument("--base", type=Path, required=True)
    nxt.add_argument("--hook-line", required=True)
    nxt.add_argument("--story", type=Path, help="JSON file with the new setup, catchy event, surprise, proof, and close.")
    nxt.add_argument("--out", type=Path, required=True)
    save = sub.add_parser("save")
    save.add_argument("--run", required=True)
    save.add_argument("--brief", type=Path, required=True)
    save.add_argument("--prompt", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "previous":
            record = previous_style(args.subject)
            print(json.dumps({"found": record is not None, "previous": record}, indent=2))
            return 0
        if args.command == "next":
            base = read_json(args.base)
            if base.get("subject_id") != args.subject:
                raise ValueError("Base brief subject does not match --subject.")
            previous = previous_style(args.subject)
            story = read_json(args.story) if args.story else None
            if story is None:
                brief = json.loads(json.dumps(base))
                brief["contract_version"] = "1.3"
                if previous:
                    brief["style_range"] = merged_range(previous, brief)
                previous_style_value = previous["style"] if previous else None
                brief["style"]["hook_type"] = choose_different(
                    sorted(attention_hook_ids()),
                    previous_style_value["hook_type"] if previous_style_value else None,
                )
                if previous_style_value and args.hook_line == previous_style_value["hook_line"]:
                    raise ValueError("The new opening line must differ from the previous saved opening line.")
                brief["style"]["hook_line"] = args.hook_line
                for field in LATER_STYLE_FACTORS + DISTANCE_STYLE_FACTORS:
                    range_field = STYLE_RANGE_FIELDS[field]
                    if range_field not in brief.get("style_range", {}):
                        raise ValueError(f"style_range.{range_field} is required for the next style.")
                    brief["style"][field] = choose_different(
                        brief["style_range"][range_field],
                        previous_style_value.get(field) if previous_style_value else None,
                    )
                shot_options = brief["style_range"]["shot_focuses"]
                brief["style"]["shot_focus"] = choose_different(
                    shot_options,
                    previous_style_value["shot_focus"] if previous_style_value and len(shot_options) > 1 else None,
                )
                brief["story_range"] = merged_story_range(previous, brief)
                if not brief["story_range"]["storyline_types"]:
                    brief["story_range"]["storyline_types"] = sorted(storyline_ids())
                previous_story = previous.get("story") if previous and isinstance(previous.get("story"), dict) else None
                brief["story"] = {
                    "storyline_type": choose_different(
                        brief["story_range"]["storyline_types"],
                        previous_story.get("storyline_type") if previous_story else None,
                    ),
                    "setup": "",
                    "catchy_event": "",
                    "surprise": "",
                    "proof": "",
                    "close": "",
                }
                write_json(args.out, brief)
                print(json.dumps({
                    "path": str(args.out),
                    "varied_from_previous": previous is not None,
                    "storyline_type": brief["story"]["storyline_type"],
                    "needs_story_beats": True,
                }))
                return 0
            brief = next_brief(base, args.hook_line, previous, story)
            write_json(args.out, brief)
            print(json.dumps({
                "path": str(args.out),
                "varied_from_previous": previous is not None,
                "storyline_type": brief["story"]["storyline_type"],
                "needs_story_beats": False,
            }))
            return 0
        prompt = args.prompt.read_text(encoding="utf-8")
        path = save_style(args.run, read_json(args.brief), prompt)
        print(json.dumps({"path": str(path)}))
        return 0
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
