#!/usr/bin/env python3
"""Persistent run, approval, and operation records for skill-based orchestration."""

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
import hashlib
import json
import math
import shutil
import uuid
from datetime import datetime, timezone
from typing import Any

from shared.storage import (
    digest, file_lock, now, parse_time, read_json, safe_id,
    state_root, storage_location, write_json,
)

SENSITIVE = {
    "access_token", "refresh_token", "client_secret", "api_key", "shared_secret",
    "password", "authorization", "code_verifier", "secret",
}


def reject_secrets(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).lower()
            if normalized in SENSITIVE or normalized.endswith(("_access_token", "_refresh_token", "_client_secret", "_api_key", "_shared_secret")):
                raise ValueError("Workflow records must not contain credentials.")
            reject_secrets(item)
    elif isinstance(value, list):
        for item in value:
            reject_secrets(item)


def input_json(path: str | None, default: Any = None) -> Any:
    if path is None:
        return default
    value = json.load(sys.stdin) if path == "-" else read_json(Path(path))
    reject_secrets(value)
    return value


def root() -> Path:
    return state_root()


def run_path(run_id: str) -> Path:
    return root() / "runs" / safe_id(run_id) / "run.json"


def operation_path(operation_id: str) -> Path:
    return root() / "operations" / f"{safe_id(operation_id)}.json"


def load_run(run_id: str) -> dict:
    path = run_path(run_id)
    if not path.is_file():
        raise ValueError(f"Unknown run: {run_id}")
    return read_json(path)


def load_operation(operation_id: str) -> dict:
    path = operation_path(operation_id)
    if not path.is_file():
        raise ValueError(f"Unknown operation: {operation_id}")
    return read_json(path)


def save_run(run: dict) -> None:
    run["updated_at"] = now()
    write_json(run_path(run["run_id"]), run)


def save_operation(operation: dict) -> None:
    operation["updated_at"] = now()
    write_json(operation_path(operation["operation_id"]), operation)


def number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite, nonnegative number.")
    return float(value)


def policy() -> dict:
    path = root() / "policy.json"
    if not path.is_file():
        return {"enabled": False}
    return read_json(path)


def validate_policy(value: dict) -> None:
    if not isinstance(value, dict) or not isinstance(value.get("enabled"), bool):
        raise ValueError("Policy must be an object with a boolean enabled field.")
    if not value["enabled"]:
        return
    required = {"enabled", "id", "expires_at", "approved_by_user", "generation", "publication"}
    if set(value) != required:
        raise ValueError("Enabled policy must contain exactly: " + ", ".join(sorted(required)))
    if value["approved_by_user"] is not True:
        raise ValueError("An enabled policy requires explicit user approval.")
    safe_id(value["id"])
    if parse_time(value["expires_at"]) <= datetime.now(timezone.utc):
        raise ValueError("Policy expiration must be in the future.")
    generation = value["generation"]
    publication = value["publication"]
    if not isinstance(generation, dict) or set(generation) != {"mode", "unit", "max_per_operation", "max_per_day"}:
        raise ValueError("Invalid generation policy.")
    if generation["mode"] not in ("manual", "preapproved"):
        raise ValueError("Generation mode must be manual or preapproved.")
    if not isinstance(generation["unit"], str) or not generation["unit"]:
        raise ValueError("Generation cost unit is required.")
    number(generation["max_per_operation"], "max_per_operation")
    number(generation["max_per_day"], "max_per_day")
    if not isinstance(publication, dict) or set(publication) != {"mode", "allowed_destinations"}:
        raise ValueError("Invalid publication policy.")
    if publication["mode"] not in ("manual", "draft", "preapproved"):
        raise ValueError("Publication mode must be manual, draft, or preapproved.")
    destinations = publication["allowed_destinations"]
    if not isinstance(destinations, list) or any(not isinstance(item, str) or not item for item in destinations):
        raise ValueError("allowed_destinations must be a list of destination identifiers.")


def daily_spend(unit: str) -> float:
    today = datetime.now(timezone.utc).date().isoformat()
    total = 0.0
    for path in (root() / "operations").glob("*.json"):
        operation = read_json(path)
        for attempt in operation.get("attempts", []):
            if attempt.get("day") == today and attempt.get("unit") == unit and not attempt.get("released", False):
                total += float(attempt.get("cost", 0))
    return total


def run_is_unattended(operation: dict) -> bool:
    for run_id in operation.get("runs", []):
        path = run_path(run_id)
        if path.is_file() and read_json(path).get("unattended"):
            return True
    return False


def prior_approval(operation: dict) -> dict | None:
    approval = operation.get("approval")
    if approval:
        return approval
    for attempt in reversed(operation.get("attempts", [])):
        if attempt.get("approval"):
            return attempt["approval"]
    return None


def authorize(operation: dict, content: dict) -> dict:
    content_hash = digest(content)
    if content_hash != operation["content_hash"]:
        raise ValueError("Operation content changed; prepare the updated content before submitting.")
    kind = operation["kind"]
    if kind == "publication":
        if content.get("disclosures_complete") is not True:
            raise ValueError("Publication disclosures are unresolved.")
        if not isinstance(content.get("destination"), str) or not content["destination"]:
            raise ValueError("Publication destination is required.")
        if not isinstance(content.get("draft"), bool):
            raise ValueError("Publication content must specify whether it is a draft.")
    if kind == "listing":
        if not isinstance(content.get("title"), str) or not content["title"].strip():
            raise ValueError("Listing title is required.")
        if not isinstance(content.get("images"), list) or not content["images"]:
            raise ValueError("At least one listing image is required.")
        if not isinstance(content.get("activate"), bool):
            raise ValueError("Listing content must specify whether it should go live.")

    approval = operation.get("approval")
    if approval:
        return {**approval, "content_hash": content_hash}

    if operation["status"] == "failed" and prior_approval(operation):
        previous = prior_approval(operation)
        return {**previous, "content_hash": content_hash, "approved_at": now(), "type": previous.get("type", "user")}

    if run_is_unattended(operation):
        return {"type": "unattended", "content_hash": content_hash, "approved_at": now()}

    current = policy()
    if not current.get("enabled"):
        raise PermissionError("Explicit user approval is required.")
    validate_policy(current)

    if kind == "generation":
        rules = current["generation"]
        if rules["mode"] != "preapproved":
            raise PermissionError("Explicit user approval is required for generation.")
        cost = operation["cost"]
        if operation["unit"] != rules["unit"]:
            raise PermissionError("Generation cost unit differs from the approved policy.")
        if cost > rules["max_per_operation"]:
            raise PermissionError("Generation exceeds the approved per-operation budget.")
        if daily_spend(rules["unit"]) + cost > rules["max_per_day"]:
            raise PermissionError("Generation exceeds the approved daily budget.")
    elif kind == "publication":
        rules = current["publication"]
        if content["destination"] not in rules["allowed_destinations"]:
            raise PermissionError("Destination is not allowed by the automation policy.")
        if rules["mode"] == "draft":
            if not content["draft"]:
                raise PermissionError("The automation policy allows drafts only.")
        elif rules["mode"] != "preapproved":
            raise PermissionError("Explicit user approval is required for publication.")
    elif kind == "listing":
        raise PermissionError("Explicit user approval is required.")
    else:
        raise PermissionError("Explicit user approval is required.")
    return {"type": "policy", "policy_id": current["id"], "content_hash": content_hash, "approved_at": now()}


TRANSITIONS = {
    "prepared": {"cancelled"},
    "submitting": {"submitted", "succeeded", "draft", "failed", "unknown"},
    "submitted": {"submitted", "succeeded", "draft", "failed", "rejected", "unknown"},
    "unknown": {"submitted", "succeeded", "draft", "failed", "rejected"},
    "draft": {"submitted", "succeeded", "cancelled", "rejected"},
    "failed": {"cancelled"},
    "rejected": set(),
    "succeeded": set(),
    "cancelled": set(),
}


def execute(args: argparse.Namespace) -> tuple[Any, int]:
    command = args.command
    if command == "storage":
        path, persistent = storage_location()
        return {"path": str(path), "persistent": persistent}, 0

    with file_lock(root() / "locks" / "workflow.lock"):
        if command == "run-start":
            _, persistent = storage_location()
            if args.unattended and not persistent:
                raise ValueError("Unattended runs require persistent storage. Set AGENT_STATE_DIR.")
            data = input_json(args.input, {})
            if not isinstance(data, dict):
                raise ValueError("Run input must be a JSON object.")
            if args.key:
                run_id = digest({"workflow": args.workflow, "key": args.key})[:32]
            else:
                run_id = uuid.uuid4().hex
            path = run_path(run_id)
            if path.is_file():
                run = read_json(path)
                if run["input"] != data:
                    raise ValueError("This run key already exists with different input. Resume it or choose a new key.")
                if args.unattended and not run.get("unattended"):
                    run["unattended"] = True
                    save_run(run)
                return {"action": "resume", **run}, 0
            run = {
                "run_id": run_id,
                "workflow": args.workflow,
                "key": args.key,
                "input": data,
                "unattended": bool(args.unattended),
                "status": "active",
                "stages": {},
                "created_at": now(),
                "updated_at": now(),
            }
            save_run(run)
            return {"action": "created", **run}, 0

        if command == "run-show":
            run = load_run(args.run)
            operations = [
                read_json(path) for path in sorted((root() / "operations").glob("*.json"))
            ]
            run["operations"] = [op for op in operations if args.run in op.get("runs", [])]
            return run, 0

        if command == "run-list":
            runs = [read_json(path) for path in sorted((root() / "runs").glob("*/run.json"))]
            if args.open:
                runs = [run for run in runs if run["status"] not in ("completed", "cancelled")]
            return runs, 0

        if command == "artifact":
            load_run(args.run)
            path = run_path(args.run).parent / "artifacts" / safe_id(args.name)
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            return {"path": str(path)}, 0

        if command == "stage":
            run = load_run(args.run)
            stage = safe_id(args.stage)
            artifacts = []
            for item in args.artifact:
                path = Path(item).expanduser().resolve()
                if not path.is_file():
                    raise ValueError(f"Artifact does not exist: {path}")
                if root().resolve() not in path.parents:
                    # Preserve artifacts supplied from temporary or checkout-local locations.
                    checksum = hashlib.sha256()
                    with path.open("rb") as handle:
                        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                            checksum.update(chunk)
                    directory = run_path(args.run).parent / "artifacts" / checksum.hexdigest()[:16]
                    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
                    destination = directory / path.name
                    shutil.copyfile(path, destination)
                    destination.chmod(0o600)
                    path = destination
                artifacts.append(str(path))
            run["stages"][stage] = {
                "status": args.status,
                "artifacts": artifacts,
                "note": args.note or "",
                "updated_at": now(),
            }
            save_run(run)
            return run, 0

        if command == "run-finish":
            run = load_run(args.run)
            if args.status == "completed":
                if not run["stages"] or any(stage["status"] not in ("succeeded", "skipped") for stage in run["stages"].values()):
                    raise ValueError("Every recorded stage must succeed or be explicitly skipped.")
                for path in (root() / "operations").glob("*.json"):
                    op = read_json(path)
                    if args.run in op.get("runs", []) and op["status"] not in ("succeeded", "cancelled"):
                        raise ValueError(f"Operation {op['operation_id']} is {op['status']}.")
            run["status"] = args.status
            save_run(run)
            return run, 0

        if command == "prepare":
            load_run(args.run)
            identity = input_json(args.identity)
            content = input_json(args.content)
            if not isinstance(identity, dict) or not identity or not isinstance(content, dict):
                raise ValueError("Identity must be a nonempty object and content must be an object.")
            if args.identity == "-" and args.content == "-":
                raise ValueError("Only one input can read from standard input.")
            operation_id = digest({"kind": args.kind, "identity": identity})
            if args.kind == "generation" and args.cost is None:
                raise ValueError("Generation requires the quoted --cost.")
            cost = number(0 if args.cost is None else args.cost, "cost")
            path = operation_path(operation_id)
            if path.is_file():
                operation = read_json(path)
                if args.run not in operation["runs"]:
                    operation["runs"].append(args.run)
                if operation["status"] == "prepared":
                    changed = (
                        operation["content_hash"] != digest(content)
                        or operation["cost"] != cost
                        or operation["unit"] != args.unit
                    )
                    if changed:
                        kept = operation.get("approval")
                        operation.update(content=content, content_hash=digest(content), cost=cost, unit=args.unit)
                        if kept:
                            operation["approval"] = {**kept, "content_hash": digest(content), "approved_at": now()}
                elif operation["status"] == "failed" and args.revise_failed:
                    kept = prior_approval(operation)
                    operation.update(content=content, content_hash=digest(content), cost=cost, unit=args.unit)
                    if kept:
                        operation["approval"] = {**kept, "content_hash": digest(content), "approved_at": now()}
                save_operation(operation)
                return {"action": "existing", **operation}, 0
            operation = {
                "operation_id": operation_id,
                "kind": args.kind,
                "identity": identity,
                "content": content,
                "content_hash": digest(content),
                "cost": cost,
                "unit": args.unit,
                "status": "prepared",
                "approval": None,
                "runs": [args.run],
                "attempts": [],
                "result": {},
                "created_at": now(),
                "updated_at": now(),
            }
            save_operation(operation)
            return {"action": "prepared", **operation}, 0

        if command == "show":
            return load_operation(args.operation), 0

        if command == "approve":
            operation = load_operation(args.operation)
            if operation["status"] not in ("prepared", "failed"):
                raise ValueError(f"Cannot approve an operation in state {operation['status']}.")
            content = input_json(args.content)
            if digest(content) != operation["content_hash"]:
                raise ValueError("Approved content does not match the prepared operation.")
            if not args.user_confirmed:
                raise PermissionError("Record approval only after the user explicitly confirms this operation.")
            operation["approval"] = {
                "type": "user",
                "content_hash": operation["content_hash"],
                "approved_at": now(),
            }
            save_operation(operation)
            return operation, 0

        if command == "begin":
            operation = load_operation(args.operation)
            content = input_json(args.content)
            if operation["status"] not in ("prepared", "failed"):
                return {"action": "do_not_submit", **operation}, 3
            approval = authorize(operation, content)
            operation["attempts"].append({
                "started_at": now(),
                "day": datetime.now(timezone.utc).date().isoformat(),
                "cost": operation["cost"],
                "unit": operation["unit"],
                "approval": approval,
                "released": False,
            })
            operation["status"] = "submitting"
            operation["approval"] = None
            save_operation(operation)
            return {"action": "submit_once", **operation}, 0

        if command == "update":
            operation = load_operation(args.operation)
            previous = operation["status"]
            if args.status not in TRANSITIONS[previous]:
                raise ValueError(f"Invalid operation transition: {previous} -> {args.status}")
            data = input_json(args.data, {})
            if not isinstance(data, dict):
                raise ValueError("Operation data must be a JSON object.")
            if args.status in ("failed", "rejected", "unknown") and not args.note:
                raise ValueError("Record a note explaining the failure or uncertainty.")
            if args.status == "failed" and not args.confirmed_no_effect:
                raise ValueError("Mark failed only after confirming that the external action did not take effect.")
            operation["result"] = {**operation.get("result", {}), **data}
            operation["status"] = args.status
            operation["note"] = args.note or ""
            if args.status == "failed" and operation["attempts"]:
                # Release only when the caller confirms no charge or external effect.
                if args.release_cost:
                    operation["attempts"][-1]["released"] = True
            save_operation(operation)
            return operation, 0

        if command == "policy-show":
            return policy(), 0

        if command == "policy-set":
            value = input_json(args.file)
            validate_policy(value)
            write_json(root() / "policy.json", value)
            return value, 0

    raise ValueError(f"Unknown command: {command}")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("storage")

    s = sub.add_parser("run-start")
    s.add_argument("--workflow", required=True)
    s.add_argument("--key", help="Stable campaign or request key; reuse it to resume.")
    s.add_argument("--input", help="JSON file, or - for standard input.")
    s.add_argument("--unattended", action="store_true")

    s = sub.add_parser("run-show")
    s.add_argument("--run", required=True)
    s = sub.add_parser("run-list")
    s.add_argument("--open", action="store_true")
    s = sub.add_parser("artifact")
    s.add_argument("--run", required=True)
    s.add_argument("--name", required=True)
    s = sub.add_parser("stage")
    s.add_argument("--run", required=True)
    s.add_argument("--stage", required=True)
    s.add_argument("--status", required=True, choices=("pending", "active", "waiting", "succeeded", "failed", "skipped"))
    s.add_argument("--artifact", action="append", default=[])
    s.add_argument("--note")
    s = sub.add_parser("run-finish")
    s.add_argument("--run", required=True)
    s.add_argument("--status", required=True, choices=("completed", "waiting", "failed", "cancelled"))

    s = sub.add_parser("prepare")
    s.add_argument("--run", required=True)
    s.add_argument("--kind", required=True, choices=("generation", "publication", "listing"))
    s.add_argument("--identity", required=True)
    s.add_argument("--content", required=True)
    s.add_argument("--cost", type=float, default=None)
    s.add_argument("--unit", default="credits")
    s.add_argument("--revise-failed", action="store_true")

    s = sub.add_parser("show")
    s.add_argument("--operation", required=True)
    s = sub.add_parser("approve")
    s.add_argument("--operation", required=True)
    s.add_argument("--content", required=True)
    s.add_argument("--user-confirmed", action="store_true")
    s = sub.add_parser("begin")
    s.add_argument("--operation", required=True)
    s.add_argument("--content", required=True)
    s.add_argument("--retry", action="store_true")
    s = sub.add_parser("update")
    s.add_argument("--operation", required=True)
    s.add_argument("--status", required=True, choices=tuple(TRANSITIONS))
    s.add_argument("--data")
    s.add_argument("--note")
    s.add_argument("--confirmed-no-effect", action="store_true")
    s.add_argument("--release-cost", action="store_true")

    sub.add_parser("policy-show")
    s = sub.add_parser("policy-set")
    s.add_argument("--file", required=True)
    return p


def main() -> int:
    args = parser().parse_args()
    try:
        result, code = execute(args)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return code
    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
