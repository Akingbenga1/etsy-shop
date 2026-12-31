#!/usr/bin/env python3
"""Create and verify a shop listing from product facts and local images."""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import sys
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
sys.path.insert(0, str(ROOT / "scripts"))

from oauth_store import API_BASE, access_token_needs_refresh, api_key_header, load_credentials
from shared import workflow
from shared.http_client import RequestError, request_json
from shared.storage import now, state_root, write_json
from shared.validation import validate_contract
from verify_connection import Client

IMAGE_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}
MAX_IMAGE_BYTES = 20 * 1024 * 1024
WHO_MADE = {"i_did", "someone_else", "collective"}
WHEN_MADE = {
    "made_to_order", "2020_2026", "2010_2019", "2007_2009", "before_2007",
    "2000_2006", "1990s", "1980s", "1970s", "1960s", "1950s", "1940s",
    "1930s", "1920s", "1910s", "1900s", "1800s", "1700s", "before_1700",
}
CLEAR_REJECT = {400, 401, 403, 404, 409, 422}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_write_ready(creds: dict) -> None:
    missing = [name for name in ("ETSY_API_KEY", "ETSY_SHOP_ID") if not creds.get(name)]
    if not creds.get("ETSY_ACCESS_TOKEN") and not creds.get("ETSY_REFRESH_TOKEN"):
        missing.append("ETSY_ACCESS_TOKEN or ETSY_REFRESH_TOKEN")
    if missing:
        raise RuntimeError("missing credentials: " + ", ".join(missing))
    api_key_header(creds["ETSY_API_KEY"], creds.get("ETSY_SHARED_SECRET", ""))


def ensure_token(client: Client) -> None:
    expiry = client.creds.get("ETSY_TOKEN_EXPIRES_AT", "")
    if (not client.creds.get("ETSY_ACCESS_TOKEN") or access_token_needs_refresh(expiry)) and not client.refreshed:
        if client.creds.get("ETSY_REFRESH_TOKEN"):
            client.refresh()


def write_headers(client: Client, content_type: str) -> dict:
    return {
        "x-api-key": api_key_header(client.creds["ETSY_API_KEY"], client.creds.get("ETSY_SHARED_SECRET", "")),
        "Authorization": f"Bearer {client.creds['ETSY_ACCESS_TOKEN']}",
        "Accept": "application/json",
        "Content-Type": content_type,
    }


def raise_write_error(exc: RequestError) -> None:
    if exc.status in (401, 403):
        raise RuntimeError(
            "Listing write access is missing; authorize the shop again with listing write permission."
        ) from exc
    raise exc


def form_request(client: Client, method: str, path: str, fields: dict) -> dict:
    ensure_token(client)
    body = urllib.parse.urlencode(
        {key: value for key, value in fields.items() if value is not None and value != ""}
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{API_BASE}{path}",
        data=body,
        method=method,
        headers=write_headers(client, "application/x-www-form-urlencoded"),
    )
    try:
        data = request_json(request)
    except RequestError as exc:
        if exc.status == 401 and not client.refreshed and client.creds.get("ETSY_REFRESH_TOKEN"):
            client.refresh()
            return form_request(client, method, path, fields)
        raise_write_error(exc)
    if not isinstance(data, dict):
        raise RuntimeError("Marketplace returned an unexpected response.")
    return data


def upload_image(client: Client, shop_id: str, listing_id: str, path: Path, rank: int) -> dict:
    ensure_token(client)
    suffix = path.suffix.lower()
    content_type = IMAGE_TYPES.get(suffix) or mimetypes.guess_type(path.name)[0]
    if content_type not in IMAGE_TYPES.values():
        raise ValueError(f"Unsupported listing image type: {path.name}")
    boundary = uuid.uuid4().hex
    payload = path.read_bytes()
    parts = [
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="{path.name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8") + payload + b"\r\n",
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="rank"\r\n\r\n'
            f"{rank}\r\n"
        ).encode("utf-8"),
        f"--{boundary}--\r\n".encode("utf-8"),
    ]
    request = urllib.request.Request(
        f"{API_BASE}/shops/{urllib.parse.quote(shop_id, safe='')}/listings/{urllib.parse.quote(listing_id, safe='')}/images",
        data=b"".join(parts),
        method="POST",
        headers=write_headers(client, f"multipart/form-data; boundary={boundary}"),
    )
    try:
        data = request_json(request)
    except RequestError as exc:
        if exc.status == 401 and not client.refreshed and client.creds.get("ETSY_REFRESH_TOKEN"):
            client.refresh()
            return upload_image(client, shop_id, listing_id, path, rank)
        raise_write_error(exc)
    if not isinstance(data, dict):
        raise RuntimeError("Marketplace returned an unexpected image response.")
    return data


def load_request(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Listing request must be a JSON object.")
    required = (
        "title", "description", "price", "quantity", "who_made", "when_made",
        "taxonomy_id", "activate", "images",
    )
    missing = [name for name in required if name not in data]
    if missing:
        raise ValueError("Listing request is missing: " + ", ".join(missing))
    if not isinstance(data["title"], str) or not data["title"].strip():
        raise ValueError("Listing title is required.")
    if not isinstance(data["description"], str) or not data["description"].strip():
        raise ValueError("Listing description is required.")
    if not isinstance(data["price"], (int, float)) or isinstance(data["price"], bool) or data["price"] <= 0:
        raise ValueError("Listing price must be a positive number.")
    if not isinstance(data["quantity"], int) or isinstance(data["quantity"], bool) or data["quantity"] < 1:
        raise ValueError("Listing quantity must be a positive integer.")
    if data["who_made"] not in WHO_MADE:
        raise ValueError("who_made must be i_did, someone_else, or collective.")
    if data["when_made"] not in WHEN_MADE:
        raise ValueError("when_made is not a supported value.")
    if not isinstance(data["taxonomy_id"], int) or isinstance(data["taxonomy_id"], bool) or data["taxonomy_id"] < 1:
        raise ValueError("taxonomy_id must be a positive integer.")
    if not isinstance(data["activate"], bool):
        raise ValueError("activate must be true or false.")
    listing_type = data.get("type", "physical")
    if listing_type not in ("physical", "download", "both"):
        raise ValueError("type must be physical, download, or both.")
    images = data["images"]
    if not isinstance(images, list) or not images:
        raise ValueError("At least one listing image is required.")
    resolved = []
    for item in images:
        if not isinstance(item, dict) or not item.get("path"):
            raise ValueError("Each image needs a local path.")
        source = item.get("source", "uploaded")
        if source not in ("uploaded", "generated"):
            raise ValueError("Image source must be uploaded or generated.")
        image_path = Path(item["path"]).expanduser().resolve()
        if not image_path.is_file():
            raise ValueError(f"Listing image does not exist: {image_path}")
        if image_path.stat().st_size <= 0 or image_path.stat().st_size > MAX_IMAGE_BYTES:
            raise ValueError(f"Listing image size is invalid: {image_path}")
        if image_path.suffix.lower() not in IMAGE_TYPES:
            raise ValueError(f"Unsupported listing image type: {image_path.name}")
        resolved.append({"path": image_path, "source": source, "sha256": sha256_file(image_path)})
    data["type"] = listing_type
    data["resolved_images"] = resolved
    return data


def durable_images(run_id: str, images: list[dict]) -> list[dict]:
    saved = []
    directory = workflow.run_path(run_id).parent / "artifacts" / "listing-images"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    for item in images:
        destination = directory / f"{item['sha256']}{item['path'].suffix.lower()}"
        if not destination.is_file():
            destination.write_bytes(item["path"].read_bytes())
            destination.chmod(0o600)
        saved.append({
            "local_path": str(destination),
            "sha256": item["sha256"],
            "source": item["source"],
        })
    return saved


def list_profiles(client: Client, shop_id: str) -> dict:
    quoted = urllib.parse.quote(shop_id, safe="")
    shipping = client.get(f"/shops/{quoted}/shipping-profiles")
    readiness = client.get(f"/shops/{quoted}/readiness-state-definitions")
    return {
        "shipping_profiles": shipping.get("results", shipping),
        "readiness_states": readiness.get("results", readiness),
    }


def verify_listing(client: Client, listing_id: str, expected_images: int) -> dict:
    listing = client.get(
        f"/listings/{urllib.parse.quote(listing_id, safe='')}?includes=Images"
    )
    images = listing.get("images") or []
    if str(listing.get("listing_id")) != str(listing_id):
        raise RuntimeError("Verified listing ID does not match the created listing.")
    if not isinstance(images, list) or len(images) < expected_images:
        raise RuntimeError("Listing images were not confirmed on the shop listing.")
    if listing.get("state") not in ("draft", "active"):
        raise RuntimeError(f"Listing state is {listing.get('state')!r}, not draft or active.")
    if not listing.get("url"):
        raise RuntimeError("Verified listing has no URL.")
    return listing


def record_failure(operation_id: str, listing_id: str, exc: Exception) -> None:
    confirmed_clear = (
        not listing_id
        and (
            isinstance(exc, (ValueError, RuntimeError))
            or (isinstance(exc, RequestError) and exc.status in CLEAR_REJECT)
        )
    )
    status = "failed" if confirmed_clear else "unknown"
    args = ["update", "--operation", operation_id, "--status", status, "--note", str(exc)]
    if status == "failed":
        args.append("--confirmed-no-effect")
    try:
        workflow.execute(workflow.parser().parse_args(args))
    except Exception:
        pass


def create(run_id: str, operation_id: str, request_path: Path) -> tuple[dict, int]:
    workflow.load_run(run_id)
    request = load_request(request_path)
    client = Client()
    require_write_ready(client.creds)
    shop_id = client.creds["ETSY_SHOP_ID"]
    started, code = workflow.execute(workflow.parser().parse_args([
        "begin", "--operation", operation_id, "--content", str(request_path),
    ]))
    if code:
        return started, code

    listing_id = ""
    try:
        images = durable_images(run_id, request["resolved_images"])
        fields = {
            "quantity": request["quantity"],
            "title": request["title"].strip(),
            "description": request["description"].strip(),
            "price": request["price"],
            "who_made": request["who_made"],
            "when_made": request["when_made"],
            "taxonomy_id": request["taxonomy_id"],
            "type": request["type"],
            "is_supply": str(bool(request.get("is_supply", False))).lower(),
        }
        for optional in ("shipping_profile_id", "readiness_state_id", "return_policy_id"):
            if request.get(optional):
                fields[optional] = request[optional]
        created = form_request(
            client, "POST", f"/shops/{urllib.parse.quote(shop_id, safe='')}/listings", fields
        )
        listing_id = str(created.get("listing_id") or "")
        if not listing_id:
            raise RuntimeError("Marketplace created no listing ID.")
        workflow.execute(workflow.parser().parse_args([
            "update", "--operation", operation_id, "--status", "submitted",
            "--data", _temp_json({"listing_id": listing_id}),
        ]))
        for index, item in enumerate(request["resolved_images"], start=1):
            upload_image(client, shop_id, listing_id, item["path"], index)
        if request["activate"]:
            activate = {"state": "active"}
            for optional in ("shipping_profile_id", "readiness_state_id", "return_policy_id"):
                if request.get(optional):
                    activate[optional] = request[optional]
            if request["type"] == "physical" and not request.get("shipping_profile_id"):
                raise ValueError("A live physical listing needs an existing shipping_profile_id.")
            if request["type"] == "physical" and not request.get("readiness_state_id"):
                raise ValueError("A live physical listing needs an existing readiness_state_id.")
            form_request(
                client,
                "PATCH",
                f"/shops/{urllib.parse.quote(shop_id, safe='')}/listings/{urllib.parse.quote(listing_id, safe='')}",
                activate,
            )
        listing = verify_listing(client, listing_id, len(images))
        receipt = {
            "contract_version": "1.0",
            "run_id": run_id,
            "shop_id": str(shop_id),
            "listing_id": listing_id,
            "state": listing["state"] if listing["state"] in ("draft", "active") else "draft",
            "title": listing.get("title") or request["title"].strip(),
            "url": listing["url"],
            "image_count": len(listing.get("images") or []),
            "images": images,
            "verification": {"status": "ready", "checked_at": now()},
        }
        validate_contract("shop-listing", receipt)
        artifact = workflow.run_path(run_id).parent / "artifacts" / "listing.json"
        write_json(artifact, receipt)
        workflow.execute(workflow.parser().parse_args([
            "update", "--operation", operation_id, "--status", "succeeded",
            "--data", _temp_json({
                "listing_id": listing_id,
                "url": receipt["url"],
                "state": receipt["state"],
                "artifact": str(artifact),
            }),
        ]))
        return {"action": "created", "listing": receipt, "artifact": str(artifact)}, 0
    except Exception as exc:
        record_failure(operation_id, listing_id, exc)
        raise


def _temp_json(value: dict) -> str:
    path = state_root() / "tmp" / f"{uuid.uuid4().hex}.json"
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    write_json(path, value)
    return str(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("profiles")
    create_parser = sub.add_parser("create")
    create_parser.add_argument("--run", required=True)
    create_parser.add_argument("--operation", required=True)
    create_parser.add_argument("--request", required=True, type=Path)
    args = parser.parse_args()
    try:
        client = Client()
        require_write_ready(client.creds)
        if args.command == "profiles":
            print(json.dumps(list_profiles(client, client.creds["ETSY_SHOP_ID"]), indent=2, ensure_ascii=False))
            return 0
        result, code = create(args.run, args.operation, args.request)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return code
    except (RuntimeError, ValueError, OSError, RequestError, PermissionError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
