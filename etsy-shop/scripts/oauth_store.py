"""Load and persist marketplace OAuth credentials for this adapter."""

from __future__ import annotations

import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from shared import credentials
from shared.http_client import RequestError, request_json
from shared.storage import parse_dotenv, read_json, update_dotenv, write_json

ENV_LOCAL = ROOT / ".env.local"
CRED_JSON = ROOT / "config" / "credentials.local.json"
TOKEN_URL = "https://api.etsy.com/v3/public/oauth/token"
API_BASE = "https://api.etsy.com/v3/application"
SKEW = timedelta(seconds=120)

JSON_TO_ENV = {
    "api_key": "ETSY_API_KEY",
    "shared_secret": "ETSY_SHARED_SECRET",
    "access_token": "ETSY_ACCESS_TOKEN",
    "refresh_token": "ETSY_REFRESH_TOKEN",
    "shop_id": "ETSY_SHOP_ID",
    "redirect_uri": "ETSY_REDIRECT_URI",
    "token_expires_at": "ETSY_TOKEN_EXPIRES_AT",
}
ENV_TO_JSON = {v: k for k, v in JSON_TO_ENV.items()}
TOKEN_ENV_KEYS = ("ETSY_ACCESS_TOKEN", "ETSY_REFRESH_TOKEN", "ETSY_TOKEN_EXPIRES_AT")

StoreKind = Literal["env", "json", "state", "environ"]


def config() -> credentials.CredentialConfig:
    return credentials.CredentialConfig(
        name="etsy-shop",
        prefix="ETSY",
        env_file=ENV_LOCAL,
        fields=tuple(key.removeprefix("ETSY_") for key in JSON_TO_ENV.values()),
        json_file=CRED_JSON,
        json_mapping=tuple(JSON_TO_ENV.items()),
    )


def load_dotenv(path: Path) -> dict[str, str]:
    return parse_dotenv(path)


def load_credentials() -> tuple[dict[str, str], Path | None, StoreKind]:
    cfg = config()
    values, source, kind = credentials.load(cfg)
    return credentials.load_account(cfg, values), source, kind  # type: ignore[return-value]


def api_key_header(api_key: str, shared_secret: str = "") -> str:
    if not api_key:
        raise RuntimeError("missing credentials: ETSY_API_KEY")
    if ":" in api_key:
        first, _, second = api_key.partition(":")
        if first and second:
            return api_key
        raise RuntimeError("ETSY_API_KEY contains an incomplete keystring/shared-secret pair.")
    if not shared_secret:
        raise RuntimeError("missing credentials: ETSY_SHARED_SECRET")
    return f"{api_key}:{shared_secret}"


def parse_expires_at(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        if text.isdigit():
            return datetime.fromtimestamp(int(text), tz=timezone.utc)
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (ValueError, OverflowError, OSError) as exc:
        raise ValueError("ETSY_TOKEN_EXPIRES_AT is invalid; use a Unix timestamp or an ISO 8601 timestamp.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def format_expires_at(when: datetime) -> str:
    return when.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def access_token_needs_refresh(expires_at: str, now: datetime | None = None) -> bool:
    parsed = parse_expires_at(expires_at)
    if parsed is None:
        return False
    moment = now or datetime.now(timezone.utc)
    return parsed <= moment + SKEW


def seconds_until_refresh(expires_at: str, now: datetime | None = None) -> float:
    parsed = parse_expires_at(expires_at)
    if parsed is None:
        return 0.0
    moment = now or datetime.now(timezone.utc)
    return max(0.0, (parsed - SKEW - moment).total_seconds())


def persist_tokens(source: Path | None, kind: StoreKind, updates: dict[str, str]) -> None:
    """Compatibility wrapper; callers performing a refresh must hold the credential lock."""
    if kind == "env" and source is not None:
        update_dotenv(source, updates)
    elif kind == "json" and source is not None:
        raw = read_json(source) if source.is_file() else {}
        for key, value in updates.items():
            raw[ENV_TO_JSON[key]] = value
        write_json(source, raw)
    elif kind == "state":
        credentials.save(config(), updates)
    else:
        raise RuntimeError("No credential storage is available.")


def token_request(fields: dict[str, str], previous_refresh: str = "") -> dict[str, str]:
    request = urllib.request.Request(
        TOKEN_URL,
        data=urllib.parse.urlencode(fields).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        method="POST",
    )
    try:
        payload = request_json(request)
    except RequestError as exc:
        if exc.ambiguous:
            raise RequestError(
                f"{exc}. Token exchange outcome is unknown; check the saved authorization before retrying.",
                status=exc.status,
                transient=False,
                ambiguous=True,
                code=exc.code,
            ) from exc
        raise
    if not isinstance(payload, dict) or not isinstance(payload.get("access_token"), str) or not payload["access_token"]:
        raise RuntimeError("Token endpoint returned no access_token.")
    try:
        expires_in = int(payload.get("expires_in", 3600))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Token endpoint returned an invalid expires_in.") from exc
    if expires_in <= 0:
        raise RuntimeError("Token endpoint returned an invalid expires_in.")
    return {
        "ETSY_ACCESS_TOKEN": payload["access_token"],
        "ETSY_REFRESH_TOKEN": payload.get("refresh_token") or previous_refresh,
        "ETSY_TOKEN_EXPIRES_AT": format_expires_at(datetime.now(timezone.utc) + timedelta(seconds=expires_in)),
    }


def exchange_refresh_token(api_key: str, refresh_token: str) -> dict[str, str]:
    return token_request(
        {"grant_type": "refresh_token", "client_id": api_key, "refresh_token": refresh_token},
        previous_refresh=refresh_token,
    )


def refresh_and_persist(
    creds: dict[str, str] | None = None,
    source: Path | None = None,
    kind: StoreKind | None = None,
    *,
    if_needed: bool = False,
) -> tuple[dict[str, str], str]:
    cfg = config()
    with cfg.lock():
        current, _, _ = load_credentials()
        if creds is not None:
            previous = creds.get("ETSY_ACCESS_TOKEN", "")
            if current.get("ETSY_ACCESS_TOKEN") and previous != current.get("ETSY_ACCESS_TOKEN"):
                # Another process completed a refresh while this caller was waiting.
                return current, current.get("ETSY_TOKEN_EXPIRES_AT", "")
        if if_needed and current.get("ETSY_ACCESS_TOKEN") and current.get("ETSY_TOKEN_EXPIRES_AT"):
            if not access_token_needs_refresh(current["ETSY_TOKEN_EXPIRES_AT"]):
                return current, current["ETSY_TOKEN_EXPIRES_AT"]

        api_key = current.get("ETSY_API_KEY", "")
        refresh_token = current.get("ETSY_REFRESH_TOKEN", "")
        missing = [
            name
            for name, value in (("ETSY_API_KEY", api_key), ("ETSY_REFRESH_TOKEN", refresh_token))
            if not value
        ]
        if missing:
            raise RuntimeError("missing credentials: " + ", ".join(missing))
        credentials.prepare(cfg)
        updates = exchange_refresh_token(api_key, refresh_token)
        credentials.save(cfg, updates)
        merged, _, _ = load_credentials()
        return merged, updates["ETSY_TOKEN_EXPIRES_AT"]
