#!/usr/bin/env python3
"""PostPulse adapter helpers used by the publishing skill."""

from __future__ import annotations

import argparse
import hmac
import json
import mimetypes
import secrets
import sys
import time
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from shared import credentials, workflow
from shared.http_client import RequestError, request_json
from shared.storage import file_lock, now, parse_time, read_json, state_root, write_json
from shared.validation import check_media

SCOPES = (
    "offline_access postpulse-api/accounts.read postpulse-api/api "
    "postpulse-api/media.write postpulse-api/posts.read postpulse-api/posts.write"
)


def config() -> credentials.CredentialConfig:
    return credentials.CredentialConfig(
        name="tiktok-ads",
        prefix="POSTPULSE",
        env_file=ROOT / ".env.local",
        fields=(
            "CLIENT_ID", "CLIENT_SECRET", "REDIRECT_URI", "ACCESS_TOKEN",
            "REFRESH_TOKEN", "TOKEN_EXPIRES_AT", "AUTH_BASE", "API_BASE",
        ),
    )


def load() -> dict[str, str]:
    values, _, _ = credentials.load(config())
    values["POSTPULSE_AUTH_BASE"] = values.get("POSTPULSE_AUTH_BASE") or "https://auth.post-pulse.com"
    values["POSTPULSE_API_BASE"] = values.get("POSTPULSE_API_BASE") or "https://api.post-pulse.com"
    for key in ("POSTPULSE_AUTH_BASE", "POSTPULSE_API_BASE"):
        parsed = urllib.parse.urlsplit(values[key])
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError(f"{key} must be an HTTPS URL.")
    return values


def require(values: dict, *names: str) -> None:
    missing = [name for name in names if not values.get(name)]
    if missing:
        raise RuntimeError("missing credentials: " + ", ".join(missing))


def json_request(url: str, method: str, body=None, token: str | None = None):
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return request_json(urllib.request.Request(url, data=data, headers=headers, method=method))


def token_values(payload, *, require_refresh: bool = True) -> dict[str, str]:
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise RuntimeError("PostPulse returned no access token.")
    if require_refresh and not payload.get("refresh_token"):
        raise RuntimeError("PostPulse returned no refresh token; authorize again with offline_access.")
    expires = int(payload.get("expires_in") or 0)
    if expires <= 0:
        raise RuntimeError("PostPulse returned an invalid token expiration.")
    expiry = datetime.now(timezone.utc) + timedelta(seconds=expires)
    return {
        "POSTPULSE_ACCESS_TOKEN": payload["access_token"],
        "POSTPULSE_REFRESH_TOKEN": payload.get("refresh_token", ""),
        "POSTPULSE_TOKEN_EXPIRES_AT": expiry.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }


def refresh(previous_access: str | None = None, *, force: bool = False) -> dict[str, str]:
    cfg = config()
    with cfg.lock():
        values = load()
        access = values.get("POSTPULSE_ACCESS_TOKEN", "")
        if previous_access is not None and access and access != previous_access:
            return values
        expiry = values.get("POSTPULSE_TOKEN_EXPIRES_AT", "")
        if not force and access and expiry:
            if parse_time(expiry) > datetime.now(timezone.utc) + timedelta(seconds=120):
                return values
        require(values, "POSTPULSE_CLIENT_ID", "POSTPULSE_CLIENT_SECRET", "POSTPULSE_REFRESH_TOKEN")
        credentials.prepare(cfg)
        try:
            payload = json_request(
                values["POSTPULSE_AUTH_BASE"].rstrip("/") + "/oauth/token",
                "POST",
                {
                    "grant_type": "refresh_token",
                    "client_id": values["POSTPULSE_CLIENT_ID"],
                    "client_secret": values["POSTPULSE_CLIENT_SECRET"],
                    "refresh_token": values["POSTPULSE_REFRESH_TOKEN"],
                },
            )
        except RequestError as exc:
            if exc.ambiguous:
                raise RequestError(
                    f"{exc}. Token refresh outcome is unknown; do not reuse the old refresh token automatically.",
                    status=exc.status, ambiguous=True,
                ) from exc
            raise
        credentials.save(cfg, token_values(payload))
        return load()


def access_values() -> dict[str, str]:
    values = load()
    expiry = values.get("POSTPULSE_TOKEN_EXPIRES_AT", "")
    if not values.get("POSTPULSE_ACCESS_TOKEN"):
        return refresh(force=True)
    if expiry and parse_time(expiry) <= datetime.now(timezone.utc) + timedelta(seconds=120):
        return refresh(values["POSTPULSE_ACCESS_TOKEN"], force=True)
    return values


def api(method: str, path: str, body=None, *, raw: bytes | None = None, content_type: str | None = None):
    if not path.startswith("/v1/") or path.startswith("//"):
        raise ValueError("API path must start with /v1/.")

    def send(values):
        url = values["POSTPULSE_API_BASE"].rstrip("/") + path
        if raw is None:
            return json_request(url, method, body, values["POSTPULSE_ACCESS_TOKEN"])
        request = urllib.request.Request(
            url,
            data=raw,
            method=method,
            headers={
                "Authorization": f"Bearer {values['POSTPULSE_ACCESS_TOKEN']}",
                "Content-Type": content_type or "application/octet-stream",
                "Accept": "application/json",
            },
        )
        return request_json(request, timeout=120)

    values = access_values()
    try:
        return send(values)
    except RequestError as exc:
        if exc.status != 401:
            raise
        values = refresh(values["POSTPULSE_ACCESS_TOKEN"], force=True)
        return send(values)


def session_file() -> Path:
    return state_root() / "credentials" / "postpulse-oauth-session.json"


def auth_start():
    cfg = config()
    with cfg.lock():
        values = load()
        require(values, "POSTPULSE_CLIENT_ID", "POSTPULSE_CLIENT_SECRET", "POSTPULSE_REDIRECT_URI")
        redirect = urllib.parse.urlsplit(values["POSTPULSE_REDIRECT_URI"])
        if redirect.scheme != "https" or not redirect.netloc or redirect.fragment or redirect.query:
            raise ValueError("POSTPULSE_REDIRECT_URI must be a registered HTTPS URL without a query or fragment.")
        credentials.prepare(cfg)
        state = secrets.token_urlsafe(32)
        write_json(session_file(), {
            "state": state,
            "redirect_uri": values["POSTPULSE_REDIRECT_URI"],
            "client_id": values["POSTPULSE_CLIENT_ID"],
            "expires_at": time.time() + 600,
        })
    query = urllib.parse.urlencode({
        "client_id": values["POSTPULSE_CLIENT_ID"],
        "response_type": "code",
        "redirect_uri": values["POSTPULSE_REDIRECT_URI"],
        "scope": SCOPES,
        "state": state,
        "audience": "https://api.post-pulse.com",
    })
    return {"authorization_url": values["POSTPULSE_AUTH_BASE"].rstrip("/") + "/authorize?" + query}


def auth_complete(redirect_url: str):
    cfg = config()
    with cfg.lock():
        if not session_file().is_file():
            raise RuntimeError("No PostPulse authorization is pending.")
        session = read_json(session_file())
        if time.time() > session["expires_at"]:
            session_file().unlink()
            raise RuntimeError("PostPulse authorization expired; start again.")
        supplied = urllib.parse.urlsplit(redirect_url.strip())
        expected = urllib.parse.urlsplit(session["redirect_uri"])
        supplied_origin = (supplied.scheme.lower(), supplied.netloc.lower(), supplied.path or "/")
        expected_origin = (expected.scheme.lower(), expected.netloc.lower(), expected.path or "/")
        if supplied_origin != expected_origin:
            raise ValueError("Redirect URL does not match the registered redirect URI.")
        params = urllib.parse.parse_qs(supplied.query)
        states = params.get("state", [])
        if len(states) != 1 or not hmac.compare_digest(states[0].encode(), session["state"].encode()):
            raise ValueError("Authorization state does not match.")
        if params.get("error"):
            session_file().unlink()
            raise RuntimeError("PostPulse authorization was denied.")
        codes = params.get("code", [])
        if len(codes) != 1 or not codes[0]:
            raise ValueError("Redirect URL contains no authorization code.")
        values = load()
        require(values, "POSTPULSE_CLIENT_ID", "POSTPULSE_CLIENT_SECRET")
        if values["POSTPULSE_CLIENT_ID"] != session["client_id"]:
            raise RuntimeError("PostPulse application changed during authorization.")
        credentials.prepare(cfg)
        session_file().unlink()
        payload = json_request(
            values["POSTPULSE_AUTH_BASE"].rstrip("/") + "/oauth/token",
            "POST",
            {
                "grant_type": "authorization_code",
                "client_id": values["POSTPULSE_CLIENT_ID"],
                "client_secret": values["POSTPULSE_CLIENT_SECRET"],
                "code": codes[0],
                "redirect_uri": session["redirect_uri"],
            },
        )
        credentials.save(cfg, token_values(payload), replace_grant=True)
    return {"authorized": True}


def upload(path: Path):
    path = path.expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"Media file does not exist: {path}")
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    size = path.stat().st_size
    if size <= 100 * 1024 * 1024:
        boundary = "----agent" + uuid.uuid4().hex
        filename = path.name.replace('"', "_").replace("\r", "_").replace("\n", "_")
        prefix = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8")
        body = prefix + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        result = api("POST", "/v1/media/upload", raw=body, content_type=f"multipart/form-data; boundary={boundary}")
        if not isinstance(result, dict) or not result.get("path"):
            raise RuntimeError("PostPulse upload returned no media path.")
        return {"attachment": result["path"]}

    result = api("POST", "/v1/media/upload/urls", {
        "filename": path.name, "contentType": content_type, "sizeBytes": size,
    })
    url = result["url"]
    if urllib.parse.urlsplit(url).scheme != "https":
        raise RuntimeError("PostPulse returned an insecure upload URL.")
    with path.open("rb") as handle:
        request = urllib.request.Request(url, data=handle, headers=result.get("headers", {}), method="PUT")
        request.add_header("Content-Length", str(size))
        with urllib.request.urlopen(request, timeout=300) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Media upload failed with HTTP {response.status}.")
    confirmed = api("POST", "/v1/media/upload/confirm", {"key": result["key"]})
    return {"attachment": confirmed.get("path") or result["key"]}


def import_url(url: str):
    if urllib.parse.urlsplit(url).scheme != "https":
        raise ValueError("Media import requires an HTTPS URL.")
    result = api("POST", "/v1/media/upload/import", {"url": url})
    task = urllib.parse.quote(str(result["id"]), safe="")
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        state = api("GET", f"/v1/media/upload/import/{task}")
        if state.get("state") == "READY" and state.get("s3Key"):
            return {"attachment": state["s3Key"]}
        if state.get("state") == "FAILED_PERMANENT":
            raise RuntimeError(f"Media import failed: {state.get('errorCode', 'unknown error')}")
        time.sleep(5)
    raise TimeoutError(f"Media import {task} is still pending; check its status before importing again.")


def workflow_call(command: str, **kwargs):
    return workflow.execute(argparse.Namespace(command=command, **kwargs))


def update(operation_id: str, status: str, data: dict, note: str = "", no_effect: bool = False):
    # Pass data through a private temporary file because the workflow CLI reads files.
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".json", delete=False) as handle:
        json.dump(data, handle)
        name = handle.name
    try:
        result, _ = workflow_call(
            "update", operation=operation_id, status=status, data=name, note=note,
            confirmed_no_effect=no_effect, release_cost=False,
        )
        return result
    finally:
        Path(name).unlink(missing_ok=True)


def receipt_path(operation: dict) -> Path:
    run = operation["runs"][0]
    return workflow.run_path(run).parent / "artifacts" / f"publication-{operation['operation_id'][:16]}.json"


def save_receipt(operation_id: str, response: dict, status: str = "accepted") -> dict:
    operation = workflow.load_operation(operation_id)
    content = operation["content"]
    payload = content["payload"]
    publication = payload["publications"][0]
    path = receipt_path(operation)
    previous = read_json(path) if path.is_file() else {}
    receipt = {
        **previous,
        "contract_version": "1.1",
        "run_id": operation["runs"][0],
        "operation_id": operation_id,
        "provider": "postpulse",
        "scheduled_post_id": response.get("id", previous.get("scheduled_post_id")),
        "account_id": str(publication["socialMediaAccountId"]),
        "platform": "TIKTOK",
        "media_path": content["manifest_path"],
        "media_sha256": content["media_sha256"],
        "scheduled_time": payload["scheduledTime"],
        "status": status,
        "provider_status": response.get("overallStatus", previous.get("provider_status", "")),
        "post_url": previous.get("post_url", ""),
        "submitted_at": previous.get("submitted_at") or now(),
        "checked_at": now(),
        "failure": previous.get("failure"),
        "provider_response": response,
    }
    write_json(path, receipt)
    return receipt


def publish(operation_id: str, retry: bool = False):
    operation = workflow.load_operation(operation_id)
    if operation["kind"] != "publication":
        raise ValueError("Operation is not a publication.")
    if operation["status"] not in ("prepared", "failed"):
        return {"action": "do_not_submit", "operation": operation}
    if operation["status"] == "failed":
        retry = True
    content = operation["content"]
    manifest_path = Path(content["manifest_path"])
    manifest = read_json(manifest_path)
    actual = check_media(manifest, manifest_path)
    if actual["sha256"] != content["media_sha256"]:
        raise ValueError("Publication media differs from the approved media.")
    payload = content["payload"]
    scheduled = parse_time(payload["scheduledTime"])
    if not content["draft"] and scheduled <= datetime.now(timezone.utc):
        raise ValueError("Scheduled time has passed; prepare an updated schedule.")
    if payload.get("isDraft") is not content["draft"]:
        raise ValueError("Publication draft setting is inconsistent.")
    publications = payload.get("publications")
    if not isinstance(publications, list) or len(publications) != 1:
        raise ValueError("Each publication operation must target exactly one account.")
    publication = publications[0]
    if content["destination"] != f"tiktok:{publication.get('socialMediaAccountId')}":
        raise ValueError("Publication destination does not match the approved destination.")
    settings = publication.get("platformSettings", {})
    if settings.get("type") != "TIK_TOK":
        raise ValueError("Publication platform must be TIK_TOK.")
    if settings.get("aiContent") is not manifest["source"]["ai_generated"]:
        raise ValueError("AI-content disclosure does not match the media manifest.")

    # Ensure authentication works before recording a submission attempt.
    access_values()
    import tempfile

    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".json", delete=False) as handle:
        json.dump(content, handle)
        name = handle.name
    try:
        started, code = workflow_call(
            "begin", operation=operation_id, content=name,
            retry=retry,
        )
    finally:
        Path(name).unlink(missing_ok=True)
    if code:
        return started

    try:
        response = api("POST", "/v1/posts", payload)
    except RequestError as exc:
        if exc.ambiguous or exc.status is None or (exc.status is not None and exc.status >= 500):
            update(operation_id, "unknown", {"error": str(exc)}, note=str(exc))
        else:
            update(operation_id, "failed", {"error": str(exc)}, note=str(exc), no_effect=True)
        raise
    except (RuntimeError, ValueError, OSError) as exc:
        update(operation_id, "unknown", {"error": str(exc)}, note=str(exc))
        raise

    if not isinstance(response, dict) or response.get("id") in (None, ""):
        update(operation_id, "unknown", {}, note="PostPulse response did not contain a schedule ID.")
        raise RuntimeError("Publication outcome is unknown; reconcile before retrying.")

    provider_status = response.get("overallStatus")
    status = "draft" if provider_status == "DRAFT" else "submitted"
    # Persist the provider identifier before writing the secondary receipt.
    update(operation_id, status, {
        "scheduled_post_id": response["id"],
        "provider_status": provider_status,
        "receipt_path": str(receipt_path(operation)),
    })
    receipt = save_receipt(operation_id, response, "draft" if status == "draft" else "accepted")
    return {"action": "submitted", "receipt_path": str(receipt_path(operation)), "receipt": receipt}


def check(operation_id: str):
    operation = workflow.load_operation(operation_id)
    schedule_id = operation.get("result", {}).get("scheduled_post_id")
    if schedule_id in (None, ""):
        raise ValueError("No schedule ID is recorded; reconcile the publication first.")
    response = api("GET", "/v1/posts/" + urllib.parse.quote(str(schedule_id), safe=""))
    if not isinstance(response, dict):
        raise RuntimeError("PostPulse returned an invalid publication status.")
    account = operation["content"]["destination"].split(":", 1)[1]
    publications = [
        item for item in response.get("publications", [])
        if str(item.get("socialMediaAccountId")) == account
    ]
    if len(publications) != 1:
        raise RuntimeError("Could not identify the target publication in the provider response.")
    publication = publications[0]
    provider_status = publication.get("status") or response.get("overallStatus")
    posts = publication.get("posts") or []
    link = next((post.get("permalink") for post in posts if post.get("permalink")), "")
    failure = next((post.get("errorMessage") for post in posts if post.get("errorMessage")), None)

    target = operation["status"]
    receipt_status = "accepted"
    if provider_status == "COMPLETED":
        target, receipt_status = "succeeded", "published"
    elif provider_status in ("FAILED", "PARTIALLY_COMPLETED"):
        target, receipt_status = "rejected", "failed"
    elif provider_status == "DRAFT":
        target, receipt_status = "draft", "draft"
    elif provider_status == "MEDIA_IMPORT_FAILED":
        target, receipt_status = "submitted", "media_import_failed"
    elif provider_status in ("SCHEDULED", "AWAITING_MEDIA", "IN_PROGRESS"):
        target, receipt_status = "submitted", "accepted"
    else:
        receipt_status = "unknown"

    if operation["status"] not in ("succeeded", "rejected", "cancelled"):
        if target != operation["status"] or target == "submitted":
            update(
                operation_id, target,
                {"provider_status": provider_status, "post_url": link},
                note=(failure or f"Provider status: {provider_status}") if target in ("rejected", "unknown") else "",
            )
    receipt = save_receipt(operation_id, response, receipt_status)
    receipt["post_url"] = link or receipt.get("post_url", "")
    receipt["failure"] = failure or (f"Provider status: {provider_status}" if receipt_status in ("failed", "media_import_failed") else None)
    write_json(receipt_path(operation), receipt)
    return {"receipt_path": str(receipt_path(operation)), "receipt": receipt}


def reconcile(operation_id: str):
    operation = workflow.load_operation(operation_id)
    if operation["status"] not in ("submitting", "unknown"):
        raise ValueError("Only interrupted or uncertain submissions need reconciliation.")
    content = operation["content"]
    payload = content["payload"]
    scheduled = parse_time(payload["scheduledTime"])
    query = urllib.parse.urlencode({
        "fromDate": (scheduled - timedelta(minutes=1)).isoformat(),
        "toDate": (scheduled + timedelta(minutes=1)).isoformat(),
    })
    listing = api("GET", "/v1/posts?" + query)
    if not isinstance(listing, list):
        raise RuntimeError("PostPulse returned an invalid publication list.")
    expected = payload["publications"][0]
    matches = []
    for item in listing:
        detail = api("GET", "/v1/posts/" + urllib.parse.quote(str(item["id"]), safe=""))
        for publication in detail.get("publications", []):
            if str(publication.get("socialMediaAccountId")) != str(expected["socialMediaAccountId"]):
                continue
            actual_posts = publication.get("posts") or []
            expected_posts = expected["posts"]
            if len(actual_posts) != len(expected_posts):
                continue
            same = True
            for actual, wanted in zip(actual_posts, expected_posts):
                media = [
                    entry.get("path") or entry.get("key")
                    for entry in (actual.get("media") or [])
                ]
                if actual.get("content") != wanted.get("content") or media != wanted.get("attachmentPaths"):
                    same = False
            if same:
                matches.append(detail)
    if len(matches) != 1:
        if operation["status"] == "submitting":
            update(operation_id, "unknown", {}, note=f"Reconciliation found {len(matches)} matching publications.")
        return {
            "action": "manual_review",
            "matches": [item.get("id") for item in matches],
            "message": "Do not resubmit until the provider confirms whether the original publication exists.",
        }
    detail = matches[0]
    status = "draft" if detail.get("overallStatus") == "DRAFT" else "submitted"
    update(operation_id, status, {
        "scheduled_post_id": detail["id"],
        "receipt_path": str(receipt_path(operation)),
    })
    save_receipt(operation_id, detail, "draft" if status == "draft" else "accepted")
    return check(operation_id)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("auth-start")
    sub.add_parser("auth-complete", help="Read the full redirect URL from standard input.")
    sub.add_parser("refresh")
    sub.add_parser("connection")
    sub.add_parser("accounts")
    s = sub.add_parser("upload")
    s.add_argument("file", type=Path)
    s = sub.add_parser("import-url")
    s.add_argument("url")
    s = sub.add_parser("get", help="Read a PostPulse API resource.")
    s.add_argument("path")
    for name in ("publish", "check", "reconcile"):
        s = sub.add_parser(name)
        s.add_argument("--operation", required=True)
        if name == "publish":
            s.add_argument("--retry", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "auth-start":
            result = auth_start()
        elif args.command == "auth-complete":
            result = auth_complete(sys.stdin.readline())
        elif args.command == "refresh":
            values = refresh(force=True)
            result = {"refreshed": True, "expires_at": values["POSTPULSE_TOKEN_EXPIRES_AT"]}
        elif args.command == "connection":
            values = load()
            result = {
                "access_token_present": bool(values.get("POSTPULSE_ACCESS_TOKEN")),
                "refresh_token_present": bool(values.get("POSTPULSE_REFRESH_TOKEN")),
                "expires_at": values.get("POSTPULSE_TOKEN_EXPIRES_AT", ""),
            }
        elif args.command == "accounts":
            result = api("GET", "/v1/accounts")
        elif args.command == "upload":
            result = upload(args.file)
        elif args.command == "import-url":
            result = import_url(args.url)
        elif args.command == "get":
            result = api("GET", args.path)
        else:
            # Serialize status and submission handling for the same publication.
            with file_lock(state_root() / "locks" / f"publication-{workflow.safe_id(args.operation)}.lock"):
                if args.command == "publish":
                    result = publish(args.operation, retry=args.retry)
                else:
                    result = {"check": check, "reconcile": reconcile}[args.command](args.operation)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (RuntimeError, ValueError, OSError, KeyError, TypeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
