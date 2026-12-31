"""Validate handoff contracts and the media they describe."""

from __future__ import annotations

import sys
from pathlib import Path

# Script launch puts this directory first on sys.path. Keep repository imports
# available without letting a shared module shadow the standard library.
_SCRIPT_DIR = Path(__file__).resolve().parent
if sys.path[:1] and Path(sys.path[0] or ".").resolve() == _SCRIPT_DIR:
    sys.path.pop(0)
_REPO = str(_SCRIPT_DIR.parent)
if _REPO not in sys.path:
    sys.path.insert(0, _REPO)

import argparse
import contextlib
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from typing import Any, Iterator

from shared.storage import REPO, now, parse_time, read_json, state_root, write_json

SUPPORTED = {
    "$schema", "title", "description", "type", "required", "properties",
    "additionalProperties", "const", "enum", "minLength", "pattern", "format",
    "items", "minItems", "exclusiveMinimum", "minimum", "anyOf", "allOf", "if", "then",
}
MAX_MEDIA_BYTES = 1024 * 1024 * 1024


def _is_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if expected == "null":
        return value is None
    raise ValueError(f"Unsupported schema type: {expected}")


def errors(value: Any, schema: dict, path: str = "$") -> list[str]:
    unknown = set(schema) - SUPPORTED
    if unknown:
        raise ValueError(f"Unsupported schema keywords: {', '.join(sorted(unknown))}")
    result: list[str] = []
    if "type" in schema and not _is_type(value, schema["type"]):
        return [f"{path}: expected {schema['type']}"]
    if "const" in schema and (value != schema["const"] or type(value) is not type(schema["const"])):
        result.append(f"{path}: expected {schema['const']!r}")
    if "enum" in schema and not any(value == item and type(value) is type(item) for item in schema["enum"]):
        result.append(f"{path}: value is not one of {schema['enum']!r}")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0) or (
            schema.get("minLength", 0) > 0 and not value.strip()
        ):
            result.append(f"{path}: value is empty or too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            result.append(f"{path}: value does not match {schema['pattern']}")
        if schema.get("format") == "uri":
            parsed = urllib.parse.urlsplit(value)
            if parsed.scheme not in ("http", "https") or not parsed.hostname or any(c.isspace() for c in value):
                result.append(f"{path}: expected an absolute HTTP or HTTPS URL")
        elif schema.get("format") == "date-time":
            try:
                parse_time(value)
            except ValueError:
                result.append(f"{path}: expected an ISO 8601 timestamp with timezone")
    if _is_type(value, "number"):
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            result.append(f"{path}: must be greater than {schema['exclusiveMinimum']}")
        if "minimum" in schema and value < schema["minimum"]:
            result.append(f"{path}: must be at least {schema['minimum']}")
    if isinstance(value, dict):
        for key in schema.get("required", []):
            if key not in value:
                result.append(f"{path}.{key}: required field is missing")
        properties = schema.get("properties", {})
        for key, item in value.items():
            if key in properties:
                result.extend(errors(item, properties[key], f"{path}.{key}"))
            elif schema.get("additionalProperties") is False:
                result.append(f"{path}.{key}: unexpected field")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            result.append(f"{path}: too few items")
        if "items" in schema:
            for index, item in enumerate(value):
                result.extend(errors(item, schema["items"], f"{path}[{index}]"))
    for child in schema.get("allOf", []):
        result.extend(errors(value, child, path))
    if "anyOf" in schema and not any(not errors(value, child, path) for child in schema["anyOf"]):
        result.append(f"{path}: does not satisfy any allowed alternative")
    if "if" in schema and not errors(value, schema["if"], path) and "then" in schema:
        result.extend(errors(value, schema["then"], path))
    return result


def validate_contract(name: str, value: Any) -> None:
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError("Invalid contract name.")
    schema = read_json(REPO / "contracts" / f"{name}.schema.json")
    found = errors(value, schema)
    if found:
        raise ValueError("\n".join(found))


def file_hash(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


@contextlib.contextmanager
def media_file(manifest: dict, manifest_path: Path) -> Iterator[Path]:
    asset = manifest["asset"]
    local = asset.get("local_path")
    if local:
        path = Path(local).expanduser()
        if not path.is_absolute():
            path = manifest_path.resolve().parent / path
        if path.is_file():
            yield path
            return
        if not asset.get("url"):
            raise ValueError(f"Media file does not exist: {path}")
    url = asset.get("url", "")
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("Media requires an existing local file or an HTTPS URL.")
    expires = asset.get("url_expires_at")
    if expires and parse_time(expires) <= parse_time(now()):
        raise ValueError("Media URL has expired; refresh the asset location from the source provider.")
    with tempfile.TemporaryDirectory(prefix="media-validation-") as directory:
        path = Path(directory) / "media"
        request = urllib.request.Request(url, headers={"User-Agent": "agent-media-validator/1.0"})
        with urllib.request.urlopen(request, timeout=60) as response, path.open("wb") as output:
            total = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_MEDIA_BYTES:
                    raise ValueError("Media exceeds the 1 GiB validation limit.")
                output.write(chunk)
        yield path


def probe(path: Path) -> dict:
    executable = shutil.which("ffprobe")
    if not executable:
        raise RuntimeError("ffprobe is required to verify media.")
    completed = subprocess.run(
        [
            executable, "-v", "error", "-show_streams", "-show_format",
            "-of", "json", str(path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if completed.returncode != 0:
        raise ValueError("Media could not be decoded as a video.")
    data = json.loads(completed.stdout)
    streams = [
        stream for stream in data.get("streams", [])
        if stream.get("codec_type") == "video" and not stream.get("disposition", {}).get("attached_pic")
    ]
    if not streams:
        raise ValueError("Media contains no video stream.")
    stream = streams[0]
    width, height = int(stream.get("width", 0)), int(stream.get("height", 0))
    rotation = 0
    for side in stream.get("side_data_list", []):
        if "rotation" in side:
            rotation = float(side["rotation"])
    if not rotation:
        rotation = float(stream.get("tags", {}).get("rotate", 0))
    if int(abs(rotation)) % 180 == 90:
        width, height = height, width
    duration = float(data.get("format", {}).get("duration") or stream.get("duration") or 0)
    if width <= 0 or height <= 0 or duration <= 0:
        raise ValueError("Media has invalid dimensions or duration.")
    return {"width": width, "height": height, "duration_seconds": duration, "sha256": file_hash(path)}


STYLE_RANGE_FIELDS = {
    "gender": "genders",
    "appearance": "appearances",
    "complexion": "complexions",
    "clothing": "clothing",
    "wardrobe_type": "wardrobe_types",
    "environment": "environments",
    "setting_type": "setting_types",
    "tone": "tones",
    "delivery": "deliveries",
    "body_language": "body_languages",
    "shot_focus": "shot_focuses",
}
LATER_STYLE_FACTORS = (
    "gender",
    "appearance",
    "clothing",
    "environment",
    "tone",
    "body_language",
)
DISTANCE_STYLE_FACTORS = (
    "complexion",
    "wardrobe_type",
    "setting_type",
    "delivery",
)
WIDE_RANGE_FIELDS = (
    "appearances",
    "complexions",
    "clothing",
    "wardrobe_types",
    "environments",
    "setting_types",
    "tones",
    "deliveries",
    "body_languages",
)
STORY_BEATS = (
    "setup",
    "catchy_event",
    "surprise",
    "proof",
    "close",
)


def attention_hook_ids() -> set[str]:
    catalog = read_json(REPO / "contracts" / "attention-hooks.json")
    hooks = catalog.get("hooks")
    if not isinstance(hooks, list) or not hooks:
        raise ValueError("Attention hook catalog is missing hooks.")
    ids = []
    for hook in hooks:
        if not isinstance(hook, dict) or not isinstance(hook.get("id"), str) or not hook["id"].strip():
            raise ValueError("Attention hook catalog contains an invalid hook.")
        ids.append(hook["id"])
    if len(ids) != len(set(ids)):
        raise ValueError("Attention hook catalog contains duplicate hook IDs.")
    return set(ids)


def storyline_ids() -> set[str]:
    catalog = read_json(REPO / "contracts" / "storylines.json")
    storylines = catalog.get("storylines")
    if not isinstance(storylines, list) or not storylines:
        raise ValueError("Storyline catalog is missing storylines.")
    ids = []
    for storyline in storylines:
        if not isinstance(storyline, dict) or not isinstance(storyline.get("id"), str) or not storyline["id"].strip():
            raise ValueError("Storyline catalog contains an invalid storyline.")
        ids.append(storyline["id"])
    if len(ids) != len(set(ids)):
        raise ValueError("Storyline catalog contains duplicate storyline IDs.")
    return set(ids)


def check_story(brief: dict) -> None:
    if brief.get("contract_version") != "1.3":
        return
    story = brief.get("story")
    story_range = brief.get("story_range")
    if not isinstance(story, dict) or not isinstance(story_range, dict):
        raise ValueError("A current brief needs a story and a story range.")
    catalog_ids = storyline_ids()
    options = story_range.get("storyline_types")
    if not isinstance(options, list) or len(options) < 6:
        raise ValueError("A new brief needs a wider story range with at least six truthful storylines.")
    if len(options) != len(set(options)):
        raise ValueError("story_range.storyline_types contains duplicate values.")
    unknown = [item for item in options if item not in catalog_ids]
    if unknown:
        raise ValueError("story_range.storyline_types contains a storyline outside the catalog.")
    if story.get("storyline_type") not in catalog_ids:
        raise ValueError("story.storyline_type is not in the storyline catalog.")
    if story.get("storyline_type") not in options:
        raise ValueError("story.storyline_type is outside story_range.storyline_types.")
    beats = []
    for field in STORY_BEATS:
        value = story.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"story.{field} is required.")
        beats.append(value.strip())
    if len(beats) != len(set(beats)):
        raise ValueError("Each story beat must add a new event.")


def check_creative_brief(
    brief: dict,
    previous: dict | None = None,
    retry_of: dict | None = None,
) -> None:
    validate_contract("creative-brief", brief)
    hook_ids = attention_hook_ids()
    if brief["style"]["hook_type"] not in hook_ids:
        raise ValueError("style.hook_type is not in the attention hook catalog.")
    for field, range_field in STYLE_RANGE_FIELDS.items():
        if (
            brief.get("contract_version") == "1.1"
            and field in DISTANCE_STYLE_FACTORS
            and field not in brief["style"]
        ):
            continue
        if field not in brief["style"] and range_field not in brief["style_range"]:
            continue
        if range_field not in brief["style_range"]:
            raise ValueError(f"style_range.{range_field} is required for style.{field}.")
        options = brief["style_range"][range_field]
        if len(options) != len(set(options)):
            raise ValueError(f"style_range.{range_field} contains duplicate values.")
        if field not in brief["style"]:
            raise ValueError(f"style.{field} is required when style_range.{range_field} is present.")
        if brief["style"][field] not in options:
            raise ValueError(f"style.{field} is outside style_range.{range_field}.")
    if brief.get("contract_version") in ("1.2", "1.3"):
        thin = [
            field for field in WIDE_RANGE_FIELDS
            if len(brief["style_range"].get(field) or []) < 3
        ]
        if thin:
            raise ValueError(
                "A new brief needs a wider style range with at least three options "
                "for appearance, complexion, clothing, wardrobe type, environment, "
                "setting type, tone, delivery, and body language."
            )
    check_story(brief)
    if previous is not None and retry_of is not None:
        raise ValueError("A creative brief check accepts either a previous brief or a retry brief.")
    if retry_of is not None:
        check_creative_brief(retry_of)
        if brief["subject_id"] != retry_of["subject_id"]:
            raise ValueError("A retry must describe the same subject.")
        if brief["style"] != retry_of["style"]:
            raise ValueError("A retry must reuse the same creative style.")
        if brief.get("story") != retry_of.get("story"):
            raise ValueError("A retry must reuse the same storyline.")
        return
    if previous is None:
        return

    check_creative_brief(previous)
    if brief.get("contract_version") != "1.3":
        raise ValueError("A new video must use the current creative brief contract.")
    if brief["subject_id"] != previous["subject_id"]:
        raise ValueError("Creative briefs must describe the same subject.")
    if brief["period"] < previous["period"]:
        raise ValueError("Creative brief period is earlier than the previous brief.")
    if brief["style"]["hook_type"] == previous["style"]["hook_type"]:
        raise ValueError("A new video must use a different attention hook type from the previous saved style.")
    if brief["style"]["hook_line"] == previous["style"]["hook_line"]:
        raise ValueError("A new video must use a different opening line from the previous saved style.")
    unchanged = [
        field for field in LATER_STYLE_FACTORS
        if brief["style"][field] == previous["style"][field]
    ]
    if unchanged:
        raise ValueError(
            "A new video must also change gender, appearance, clothing, "
            "environment, tone, and body language from the previous saved style."
        )
    previous_distance = [
        field for field in DISTANCE_STYLE_FACTORS
        if field in previous["style"]
    ]
    if previous_distance:
        unchanged_distance = [
            field for field in DISTANCE_STYLE_FACTORS
            if brief["style"][field] == previous["style"].get(field)
        ]
        if unchanged_distance:
            raise ValueError(
                "A new video must also change complexion, wardrobe type, "
                "setting type, and delivery from the previous saved style."
            )
    previous_story = previous.get("story") if isinstance(previous.get("story"), dict) else None
    if previous_story and previous_story.get("storyline_type"):
        if brief["story"]["storyline_type"] == previous_story["storyline_type"]:
            raise ValueError("A new video must use a different storyline from the previous saved story.")
        repeated_beats = [
            field for field in STORY_BEATS
            if brief["story"][field] == previous_story.get(field)
        ]
        if repeated_beats:
            raise ValueError("A new video must rewrite every story beat from the previous saved story.")


def check_media(manifest: dict, manifest_path: Path, *, prepare: bool = False) -> dict:
    if prepare:
        # Inspect the actual asset before marking a pending manifest ready.
        candidate = json.loads(json.dumps(manifest))
        candidate.setdefault("verification", {})["status"] = "pending"
        validate_contract("publishable-media", candidate)
    else:
        validate_contract("publishable-media", manifest)
        if manifest["verification"]["status"] != "ready":
            raise ValueError("Media manifest is not ready for publication.")
        candidate = manifest

    with media_file(candidate, manifest_path) as path:
        actual = probe(path)
        asset = candidate["asset"]
        numerator, denominator = (int(part) for part in asset["aspect_ratio"].split(":"))
        expected_ratio = numerator / denominator
        actual_ratio = actual["width"] / actual["height"]
        if abs(actual_ratio - expected_ratio) / expected_ratio > 0.01:
            raise ValueError(f"Media aspect ratio does not match {asset['aspect_ratio']}.")
        declared = asset.get("duration_seconds")
        if declared is not None and abs(actual["duration_seconds"] - declared) > max(1.0, declared * 0.1):
            raise ValueError("Media duration does not match the manifest.")
        if asset.get("sha256") and asset["sha256"] != actual["sha256"]:
            raise ValueError("Media checksum does not match the manifest.")

        if prepare:
            if not candidate["source"].get("media_id"):
                raise ValueError("source.media_id is required before marking media ready.")
            suffix = path.suffix.lower() if path.suffix else ".mp4"
            destination = state_root() / "media" / f"{actual['sha256']}{suffix}"
            destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            if path.resolve() != destination.resolve():
                with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as temporary:
                    temp_path = Path(temporary.name)
                try:
                    shutil.copyfile(path, temp_path)
                    temp_path.replace(destination)
                finally:
                    temp_path.unlink(missing_ok=True)
            asset["local_path"] = str(destination)
            asset["sha256"] = actual["sha256"]
            asset["duration_seconds"] = actual["duration_seconds"]
            candidate["verification"] = {
                **candidate.get("verification", {}),
                "status": "ready",
                "checked_at": now(),
            }
            validate_contract("publishable-media", candidate)
            write_json(manifest_path, candidate)
    return actual


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", help="Contract name, for example research-brief or publishable-media.")
    parser.add_argument("file", type=Path)
    parser.add_argument("--prepare-media", action="store_true", help="Inspect media, save a durable copy, and mark the manifest ready.")
    parser.add_argument("--previous", type=Path, help="Previous creative brief used to verify a new video's style change.")
    parser.add_argument("--retry-of", type=Path, help="Saved creative brief that a retry must match.")
    args = parser.parse_args()
    try:
        value = read_json(args.file)
        if args.contract == "publishable-media":
            if args.previous or args.retry_of:
                raise ValueError("--previous and --retry-of apply only to creative-brief.")
            if args.prepare_media:
                check_media(value, args.file, prepare=True)
            elif value.get("verification", {}).get("status") == "ready":
                check_media(value, args.file)
            else:
                validate_contract(args.contract, value)
        elif args.contract == "creative-brief":
            if args.prepare_media:
                raise ValueError("--prepare-media applies only to publishable-media.")
            previous = read_json(args.previous) if args.previous else None
            retry_of = read_json(args.retry_of) if args.retry_of else None
            check_creative_brief(value, previous, retry_of)
        else:
            if args.prepare_media:
                raise ValueError("--prepare-media applies only to publishable-media.")
            if args.previous or args.retry_of:
                raise ValueError("--previous and --retry-of apply only to creative-brief.")
            validate_contract(args.contract, value)
        print(json.dumps({"valid": True, "contract": args.contract, "file": str(args.file)}))
        return 0
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError, AttributeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
