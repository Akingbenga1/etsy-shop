#!/usr/bin/env python3
"""Verify Etsy API credentials and print shop + listing summary."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

from oauth_store import (
    access_token_needs_refresh,
    load_credentials,
    refresh_and_persist,
)

API_BASE = "https://api.etsy.com/v3/application"


def api_key_header(api_key: str, shared_secret: str = "") -> str:
    if shared_secret:
        return f"{api_key}:{shared_secret}"
    return api_key


def api_get(path: str, api_key: str, token: str, shared_secret: str = "") -> dict:
    req = urllib.request.Request(
        f"{API_BASE}{path}",
        headers={
            "x-api-key": api_key_header(api_key, shared_secret),
            "Authorization": f"Bearer {token}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def fetch_shop(creds: dict[str, str]) -> tuple[dict, dict]:
    api_key = creds.get("ETSY_API_KEY") or os.environ.get("ETSY_API_KEY", "")
    shared_secret = creds.get("ETSY_SHARED_SECRET") or os.environ.get("ETSY_SHARED_SECRET", "")
    token = creds.get("ETSY_ACCESS_TOKEN") or os.environ.get("ETSY_ACCESS_TOKEN", "")
    shop_id = creds.get("ETSY_SHOP_ID") or os.environ.get("ETSY_SHOP_ID", "")
    shop = api_get(f"/shops/{shop_id}", api_key, token, shared_secret)
    listings = api_get(
        f"/shops/{shop_id}/listings?state=active&limit=1",
        api_key,
        token,
        shared_secret,
    )
    return shop, listings


def ensure_fresh_token(creds, source, kind):
    expires_at = creds.get("ETSY_TOKEN_EXPIRES_AT", "")
    refresh_token = creds.get("ETSY_REFRESH_TOKEN") or os.environ.get("ETSY_REFRESH_TOKEN", "")
    if not refresh_token or kind == "environ":
        return creds
    if expires_at and access_token_needs_refresh(expires_at):
        print("Access token expired or near expiry; refreshing.")
        creds, new_expiry = refresh_and_persist(creds, source, kind)
        print(f"OK: access token refreshed; expires at {new_expiry}")
    return creds


def main() -> int:
    creds, source, kind = load_credentials()
    api_key = creds.get("ETSY_API_KEY") or os.environ.get("ETSY_API_KEY", "")
    token = creds.get("ETSY_ACCESS_TOKEN") or os.environ.get("ETSY_ACCESS_TOKEN", "")
    shop_id = creds.get("ETSY_SHOP_ID") or os.environ.get("ETSY_SHOP_ID", "")
    refresh_token = creds.get("ETSY_REFRESH_TOKEN") or os.environ.get("ETSY_REFRESH_TOKEN", "")

    missing = [n for n, v in [
        ("ETSY_API_KEY", api_key),
        ("ETSY_ACCESS_TOKEN", token),
        ("ETSY_SHOP_ID", shop_id),
    ] if not v]
    if missing:
        print("FAIL: missing credentials:", ", ".join(missing))
        print("Copy etsy-shop/.env.example to etsy-shop/.env.local and complete OAuth (see etsy-store-connect skill).")
        return 1

    try:
        creds = ensure_fresh_token(creds, source, kind)
    except RuntimeError as exc:
        print(f"FAIL: token refresh failed — {exc}")
        return 1

    try:
        shop, listings = fetch_shop(creds)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        if exc.code == 401 and refresh_token and kind != "environ":
            try:
                print("Access token rejected; refreshing and retrying once.")
                creds, new_expiry = refresh_and_persist(creds, source, kind)
                print(f"OK: access token refreshed; expires at {new_expiry}")
                shop, listings = fetch_shop(creds)
            except (RuntimeError, urllib.error.HTTPError) as retry_exc:
                print(f"FAIL: HTTP {exc.code} — {body[:500]}")
                print(f"FAIL: refresh retry — {retry_exc}")
                print("Refresh token is invalid; run the OAuth PKCE connect flow again.")
                return 1
        else:
            print(f"FAIL: HTTP {exc.code} — {body[:500]}")
            if exc.code == 401:
                print("Token may be expired. Run: python etsy-shop/scripts/refresh_token.py")
            return 1
    except urllib.error.URLError as exc:
        print(f"FAIL: network error — {exc}")
        return 1

    shop_name = shop.get("shop_name") or shop.get("title") or "(unknown)"
    count = listings.get("count", 0)
    print(f"OK: connected to shop '{shop_name}' (id={shop_id})")
    print(f"OK: active listing count={count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
