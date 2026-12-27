"""Load and persist marketplace OAuth credentials for this adapter."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parents[1]
ENV_LOCAL = ROOT / ".env.local"
CRED_JSON = ROOT / "config" / "credentials.local.json"
TOKEN_URL = "https://api.etsy.com/v3/public/oauth/token"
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

StoreKind = Literal["env", "json", "environ"]


def load_dotenv(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.is_file():
        return data
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        data[key.strip()] = value.strip()
    return data


def _from_json(raw: dict) -> dict[str, str]:
    values: dict[str, str] = {}
    for json_key, env_key in JSON_TO_ENV.items():
        value = raw.get(json_key, "")
        values[env_key] = "" if value is None else str(value)
    return values


def _from_environ() -> dict[str, str]:
    keys = list(JSON_TO_ENV.values())
    return {key: os.environ.get(key, "") for key in keys}


def load_credentials() -> tuple[dict[str, str], Path | None, StoreKind]:
    if ENV_LOCAL.is_file():
        return load_dotenv(ENV_LOCAL), ENV_LOCAL, "env"
    if CRED_JSON.is_file():
        raw = json.loads(CRED_JSON.read_text(encoding="utf-8"))
        return _from_json(raw), CRED_JSON, "json"
    return _from_environ(), None, "environ"


def parse_expires_at(raw: str) -> datetime | None:
    text = (raw or "").strip()
    if not text:
        return None
    if text.isdigit():
        return datetime.fromtimestamp(int(text), tz=timezone.utc)
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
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
    moment = now or datetime.now(timezone.utc)
    if parsed is None:
        return 0.0
    return max(0.0, (parsed - SKEW - moment).total_seconds())


def persist_tokens(
    source: Path | None,
    kind: StoreKind,
    updates: dict[str, str],
) -> None:
    if kind == "environ" or source is None:
        raise RuntimeError("No local credential file to update; persist tokens in .env.local")
    if kind == "env":
        _upsert_env(source, updates)
        return
    raw = json.loads(source.read_text(encoding="utf-8")) if source.is_file() else {}
    for env_key, value in updates.items():
        json_key = ENV_TO_JSON.get(env_key)
        if json_key:
            raw[json_key] = value
    source.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")


def _upsert_env(path: Path, updates: dict[str, str]) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            if key in updates:
                out.append(f"{key}={updates[key]}")
                seen.add(key)
                continue
        out.append(line)
    for key, value in updates.items():
        if key not in seen:
            out.append(f"{key}={value}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def exchange_refresh_token(api_key: str, refresh_token: str) -> dict[str, str]:
    body = urllib.parse.urlencode(
        {
            "grant_type": "refresh_token",
            "client_id": api_key,
            "refresh_token": refresh_token,
        }
    ).encode()
    req = urllib.request.Request(
        TOKEN_URL,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:500]
        raise RuntimeError(f"HTTP {exc.code} from token endpoint — {detail}") from exc
    access_token = payload.get("access_token", "")
    if not access_token:
        raise RuntimeError("Token endpoint returned no access_token")
    expires_in = int(payload.get("expires_in") or 3600)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    new_refresh = payload.get("refresh_token") or refresh_token
    return {
        "ETSY_ACCESS_TOKEN": access_token,
        "ETSY_REFRESH_TOKEN": new_refresh,
        "ETSY_TOKEN_EXPIRES_AT": format_expires_at(expires_at),
    }


def refresh_and_persist(
    creds: dict[str, str] | None = None,
    source: Path | None = None,
    kind: StoreKind | None = None,
) -> tuple[dict[str, str], str]:
    if creds is None or source is None or kind is None:
        creds, source, kind = load_credentials()
    api_key = creds.get("ETSY_API_KEY") or os.environ.get("ETSY_API_KEY", "")
    refresh_token = creds.get("ETSY_REFRESH_TOKEN") or os.environ.get("ETSY_REFRESH_TOKEN", "")
    missing = [name for name, value in (("ETSY_API_KEY", api_key), ("ETSY_REFRESH_TOKEN", refresh_token)) if not value]
    if missing:
        raise RuntimeError("missing credentials: " + ", ".join(missing))
    updates = exchange_refresh_token(api_key, refresh_token)
    persist_tokens(source, kind, {key: updates[key] for key in TOKEN_ENV_KEYS})
    merged = dict(creds)
    merged.update(updates)
    return merged, updates["ETSY_TOKEN_EXPIRES_AT"]
